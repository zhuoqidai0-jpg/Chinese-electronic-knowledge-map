"""Create page-local passages. Never infer a printed page or chapter."""

import time
from pathlib import Path
from .corpus import DATA, connect, add, rows, dump, json, re, uid


def passages(folder):
    meta = json.loads((folder / "manifest.json").read_text("utf8"))
    book = meta["book"].replace("波压与气动技术", "液压与气动技术")
    edition = re.search(r"第[一二三四五六七八九十\d]+版", book)
    for page in range(1, meta["pages"] + 1):
        path = folder / f"{page}.json"
        if not path.is_file():
            continue
        text = json.loads(path.read_text("utf8"))["clean"]
        if len(text) < 15:
            continue
        for offset in range(0, len(text), 280):
            part = text[offset : offset + 320]
            if len(part) < 15:
                continue
            yield dict(
                id=f"{folder.name}-{page}-{offset}",
                book=book,
                source_file=meta["book"],
                edition=edition[0] if edition else "版本待核",
                chapter="章节待核",
                page=page,
                text=part,
                active=True,
                offset=offset,
                library=True,
            )


def prepare(once=False):
    import os

    root = DATA.parent / "library"
    output = DATA / "supplement"
    output.mkdir(exist_ok=True)
    while True:
        ready = 0
        for folder in sorted(root.glob("*/manifest.json")):
            folder = folder.parent
            target = output / (folder.name + ".jsonl")
            if target.exists():
                ready += 1
                continue
            meta = json.loads((folder / "manifest.json").read_text("utf8"))
            if not all(
                (folder / f"{p}.json").is_file() for p in range(1, meta["pages"] + 1)
            ):
                continue
            data = list(passages(folder))
            if not data:
                continue
            print(meta["book"], len(data), flush=True)
            if os.getenv("LEGACY_OLLAMA_INDEX"):
                from .embed import encode

                with target.with_suffix(".bin").open("wb") as f:
                    encode(data, f)
            target.write_text("".join(dump(x) + "\n" for x in data), encoding="utf8")
            ready += 1
        if (
            ready >= max(1, len(list((DATA.parent / "book_pdf").glob("*.pdf"))) - 1)
            or once
        ):
            break
        time.sleep(5)


def link_terms(run):
    from collections import defaultdict
    from .exercises import problem

    words = defaultdict(list)
    nodes = {
        n["id"]: n for n in rows(run, "node") if n["active"] and not n.get("lexical")
    }
    for n in nodes.values():
        for term in dict.fromkeys([n["name"], *n.get("aliases", "").split("|")]):
            if len(term) >= 2:
                words[term[:2]].append((term, n["id"]))
    spans = defaultdict(set)
    refs = defaultdict(dict)
    for s in rows(run, "source"):
        if not s.get("library") or not s["active"] or problem(s):
            continue
        text = s["text"]
        flat = text.replace("\n", "")
        positions = [i for i, c in enumerate(text) if c != "\n"]
        for pos in range(len(flat) - 1):
            for term, key in words.get(flat[pos : pos + 2], ()):
                if not flat.startswith(term, pos):
                    continue
                if term.isascii() and re.search(r"[a-zA-Z0-9_]", (flat[pos-1:pos] if pos else "") + flat[pos+len(term):pos+len(term)+1]):
                    continue
                loc = (s["book"], s["page"], s["offset"] + positions[pos])
                spans[key].add(loc)
                refs[key][s["id"]] = s["book"]
    for key, hits in refs.items():
        n = nodes[key]
        before = dump(n)
        n["library_refs"] = list(dict.fromkeys(n.get("library_refs", []) + list(hits)))
        n["refs"] = list(dict.fromkeys(n["refs"] + n["library_refs"]))
        n["frequency"] = (
            n["frequency"] - n.get("library_frequency", 0) + len(spans[key])
        )
        n["library_frequency"] = len(spans[key])
        n["library_book_count"] = len(set(hits.values()))
        if dump(n) == before:
            continue
        n["version"] = n.get("version", 0) + 1
        run("update records set body=? where kind='node' and id=?", (dump(n), key))
    print("linked", len(refs))


def load():
    with connect() as run:
        for path in sorted((DATA / "supplement").glob("*.jsonl")):
            for line in path.read_text("utf8").splitlines():
                s = json.loads(line)
                if s["book"].startswith("波压与气动技术"):
                    s["source_file"] = s["book"]
                    s["book"] = s["book"].replace("波压与气动技术", "液压与气动技术")
                add(run, "source", s)
        link_terms(run)
        run(
            "insert into records values('meta','library',?) on conflict(kind,id) do update set body=excluded.body",
            (str(time.time_ns()),),
        )
        print("sources", len(rows(run, "source")))


if __name__ == "__main__":
    import sys

    if "load" in sys.argv:
        load()
    else:
        prepare("once" in sys.argv)
