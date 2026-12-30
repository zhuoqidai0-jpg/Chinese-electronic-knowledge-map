"""Enrich existing passages using reviewed, PDF-bound bibliographic page ranges.

Only bibliographic fields change. Neither OCR, source identity, page order nor the
extraction job fingerprint depends on the mapped chapter or printed page.
"""
import argparse
import hashlib
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .corpus import add, connect, dump


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def verified_index(manifest, pdf_dir=None):
    index = {}
    for b in manifest["books"]:
        book, sha = b["book"], b["sha256"]
        if not book or book in index or not re.fullmatch("[0-9a-f]{64}", sha):
            raise ValueError("invalid or duplicate book: " + book)
        file = b.get("source_file") or book
        if any(c in file for c in ("/", "\\", ":")) or not file.lower().endswith(".pdf"):
            raise ValueError("invalid PDF filename")
        if pdf_dir:
            with (pdf_dir / file).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                    raise ValueError("PDF fingerprint mismatch: " + book)
        fields = {key: b[key] for key in ("title", "authors", "publisher", "year", "edition", "isbn")}
        if (not all(str(v or "").strip() for v in fields.values())
                or "待核" in fields["edition"] or not re.fullmatch(r"\d{4}", str(b["year"]))):
            raise ValueError("incomplete bibliography: " + book)
        fields.update(source_file=file, book_sha256=sha, bibliography_basis=b.get("edition_basis", ""))
        pages = {}
        for span in b["ranges"]:
            start, end = span["start"], span["end"]
            printed = span.get("printed_start")
            if (not 1 <= start <= end <= b["pages"] or not span["chapter"].strip()
                    or not span["basis"].strip() or type(span["verified"]) is not bool
                    or printed is not None and (type(printed) is not int or printed < 1)):
                raise ValueError("invalid range: " + book)
            for p in range(start, end + 1):
                if p in pages:
                    raise ValueError(f"overlap: {book} {p}")
                pages[p] = dict(chapter=span["chapter"], chapter_basis=span["basis"],
                                chapter_verified=span["verified"])
                if printed is not None:
                    pages[p]["printed_page"] = printed + p - start
        index[book] = fields, pages
    if not index:
        raise ValueError("empty book catalog")
    return index


def enrich(source, index):
    book, page = source["book"], source["page"]
    fields, pages = index[book]
    prefix = source["id"].split("-", 1)[0]
    sha = fields["book_sha256"]
    if (prefix not in (sha[:10], sha[:16]) or source.get("book_sha256", sha) != sha
            or not source["id"].startswith(f"{prefix}-{page}-")):
        raise ValueError(f"wrong PDF identity: {source['id']}")
    if page not in pages:
        raise ValueError(f"missing page range: {book} {page}")
    mapped = pages[page]
    # The sentence-based book already has editorial headings in corpus.CHAPTERS.
    if len(prefix) == 10 and source.get("chapter") and "待核" not in source["chapter"]:
        mapped = dict(mapped, chapter=source["chapter"], chapter_verified=True,
                      chapter_basis="基准教材原章节表 corpus.CHAPTERS")
    result = {**source, **fields, **mapped}
    if "printed_page" not in mapped:
        result.pop("printed_page", None)
    return result


def reconcile(run, manifest, apply=None, pdf_dir=None):
    index = verified_index(manifest, pdf_dir)
    if apply is not None:
        run("lock table records in share row exclusive mode" if os.getenv("DATABASE_URL")
            else "begin immediate")
    changes, summary, counts = [], Counter(), Counter()
    for key, body in run("select id,body from records where kind='source' order by id"):
        old = json.loads(body)
        if not old["active"] or old["book"] not in index:
            continue
        if key != old["id"]:
            raise ValueError("source key mismatch")
        row = enrich(old, index)
        counts[row["book"]] += 1
        summary["passages"] += 1
        summary["chapters" if row["chapter_verified"] else "needs_review"] += 1
        if row.get("printed_page"):
            summary["printed_pages_linked"] += 1
        if row != old:
            row["version"] = old.get("version", 0) + 1
            changes.append((key, body, row))
    if set(counts) != set(index):
        raise ValueError(f"missing active book(s): {sorted(set(index)-set(counts))}")
    for b in manifest["books"]:
        if "passages" in b and counts[b["book"]] != b["passages"]:
            raise ValueError("active source count changed for " + b["book"])
    token = digest([manifest, [(k, digest(body)) for k, body, _ in changes]])
    result = dict(summary, books=len(counts), changed=len(changes), token=token)
    if apply is None:
        return result
    if apply != token:
        raise ValueError("stale preview: rerun without --apply")
    if not changes:
        return result
    for key, body, row in changes:
        if run("update records set body=? where kind='source' and id=? and body=?",
               (dump(row), key, body)).rowcount != 1:
            raise ValueError("concurrent source change: " + key)
    add(run, "audit", dict(id=datetime.now(timezone.utc).isoformat(), kind="provenance",
                           reason="教材书目及原页章节核对", batch=token, summary=dict(summary),
                           counts=dict(counts), delta=len(changes)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Preview or apply reviewed source metadata")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--pdf-dir", type=Path)
    parser.add_argument("--apply", help="digest returned by preview")
    options = parser.parse_args()
    document = json.loads(options.manifest.read_text("utf-8-sig"))
    with connect() as execute:
        print(dump(reconcile(execute, document, options.apply, options.pdf_dir)))
