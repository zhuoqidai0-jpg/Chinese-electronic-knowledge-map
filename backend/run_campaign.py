"""Run from a private directory. Preserve each response before acknowledging a lease."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from astra_worker import extract, MODEL


def write(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), "utf8")
    temp.replace(path)


def read(path):
    return json.loads(path.read_text("utf8"))


def log(*args):
    print(time.strftime("%F %T"), *args, flush=True)


def server(action, **data):
    command = ("sudo -n -u electrolingua sh -c 'cd /opt/electrolingua/backend && "
               "ELECTRO_DATA=/opt/electrolingua/data/out "
               "/opt/electrolingua/venv/bin/python -m app.campaign " + action + "'")
    for attempt in range(9):
        try:
            response = subprocess.run(
                ["ssh", "-F", "none", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                 "-o", "ConnectTimeout=12", os.environ["ELECTRO_SSH"], command],
                input=json.dumps(data).encode(), stdout=subprocess.PIPE, timeout=70, check=True)
            return json.loads(response.stdout)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            if getattr(exc, "returncode", 255) != 255 or attempt == 8:
                raise
            log("SSH retry", action, attempt+1)
            time.sleep(min(120, 5 * 2**attempt))


def complete(root, path):
    record = read(path)
    lease, results = record["lease"], record["results"]
    receipt = server("finish", token=lease["token"], results=results)
    record["receipt"] = receipt
    write(path, record)
    alerts = []
    capped = []
    for p in lease["passages"]:
        key = p["id"]
        state, error = receipt["states"][key]
        items = results.get(key, [])
        if state != "done":
            alerts.append(dict(page=p["page"], job=key, state=state, error=error))
            continue
        if len(items) == 5:
            capped.append(dict(page=p["page"], job=key))
        for item in items:
            if item["kind"] == "疑点":
                alerts.append(dict(page=p["page"], job=key, item=item))
    for name, entries in [("review", alerts), ("capped", capped)]:
        if entries:
            write(root/name/path.name, dict(book=lease["passages"][0]["book"], entries=entries))
    log("finished",path.stem, "review",len(alerts),"capped",len(capped))


def transfer(module, payload):
    command = ("sudo -n -u electrolingua sh -c 'cd /opt/electrolingua/backend && "
               "ELECTRO_DATA=/opt/electrolingua/data/out "
               f"/opt/electrolingua/venv/bin/python -m app.{module}'")
    subprocess.run(
        ["ssh", "-F", "none", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
         "-o", "ConnectTimeout=12", os.environ["ELECTRO_SSH"], command],
        input=json.dumps(payload).encode(), timeout=120, check=True)


def expert_pages(entries):
    """Render only referred pages from their exact PDF, outside the public assets."""
    import pypdfium2 as pdfium
    root = Path(os.environ["ELECTRO_PDFS"])
    pages = {}
    for e in entries:
        book = e["book"]
        if Path(book).name != book or not book.lower().endswith(".pdf"):
            raise ValueError("invalid PDF name")
        pages.setdefault(book, set()).add(e["page"])
    for book, numbers in pages.items():
        path = root/book
        with path.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        with pdfium.PdfDocument(path) as pdf:
            for page in sorted(numbers):
                if not 1 <= page <= len(pdf):
                    raise ValueError("invalid PDF page")
                source = pdf[page-1]
                buf = io.BytesIO()
                try:
                    bitmap = source.render(scale=1950/source.get_height())
                    bitmap.to_pil().convert("RGB").save(buf, format="JPEG", quality=89)
                    bitmap.close()
                finally:
                    source.close()
                yield dict(book=book, page=page, sha256=sha,
                           jpeg=base64.b64encode(buf.getvalue()).decode("ascii"))


def sync_experts(root, force=False):
    # Sync only open referrals. Never submit a decision on behalf of a reviewer.
    if not force and not (root/"SYNC_EXPERT").is_file():
        return
    from triage import referrals
    progress = root/"expert-sync.json"
    known = set(read(progress)) if progress.exists() and not force else set()
    entries = {hashlib.sha256(json.dumps(e,sort_keys=True).encode()).hexdigest():e
               for e in referrals(root)}
    pending = [k for k in entries if k not in known]
    for start in range(0, len(pending), 50):
        keys = pending[start:start+50]
        group = [entries[k] for k in keys]
        transfer("expert", dict(entries=group))
        if os.getenv("ELECTRO_PDFS"):
            pages = list(expert_pages(group))
            for i in range(0, len(pages), 5):
                transfer("expert_pages", pages[i:i+5])
            known.update(keys)
            write(progress, sorted(known))
        log("expert referrals synchronized", len(keys))


def run(root, include_baseline=False):
    books = read(root/"books.json")
    if len(set(books)) != 25 or len(books) != 25:
        raise ValueError("expected 25 unique books")
    if include_baseline and "电路与磁路(第三版).pdf" not in books:
        books.append("电路与磁路(第三版).pdf")
    if not set(books).issubset(server("books")):
        raise ValueError("unrecognized book")
    for name in ["results","review","capped"]:
        (root/name).mkdir(exist_ok=True)
    pending = root/"pending.json"
    if pending.exists():
        complete(root, root/"results"/read(pending))
        pending.unlink()
    log(MODEL, server("status",books=books))
    def screen_one(path):
        from triage import screen, report
        try:
            screen(root,path,write)
            log("screened",path.name,"expert total",report(root))
        except Exception as exc:
            log("screening deferred",path.name,type(exc).__name__,str(exc)[-200:])
            with (root/"deferred.log").open("a",encoding="utf8") as f:
                print(path.name,type(exc).__name__,file=f)
    def sync():
        try:
            sync_experts(root)
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
            log("expert sync deferred", type(exc).__name__)
    if os.getenv("ELECTRO_PDFS"):
        for path in sorted((root/"review").glob("*.json"),key=lambda p:p.stat().st_mtime):
            if (root/"PAUSE").exists():
                return
            if not (root/"screened"/path.name).exists():
                screen_one(path)
        sync()
    for book in books:
        while not (root/"PAUSE").exists():
            lease = server("claim",book=book)
            if lease.get("busy"):
                time.sleep(30)
                continue
            group = lease["passages"]
            if not group:
                log("queue exhausted", book,server("status",books=[book]))
                break
            log("start",book,[p["page"] for p in group])
            try:
                results = extract(group)
            except Exception as exc:
                receipt = server("finish", token=lease["token"], error=type(exc).__name__)
                if receipt.get("expired") and isinstance(exc,subprocess.TimeoutExpired):
                    log("expired during timeout; resuming from queue")
                    continue
                raise
            path = root/"results"/(lease["token"]+".json")
            write(path, dict(lease=lease,results=results))
            write(pending, path.name)
            complete(root, path)
            pending.unlink()
            write(root/"status.json",dict(book=book,updated=time.time(),jobs=server("status",books=books)))
            review = root/"review"/path.name
            if os.getenv("ELECTRO_PDFS") and review.exists():
                screen_one(review)
                sync()
        if (root/"PAUSE").exists():
            log("paused")
            return
    sync()
    log("completed",server("status",books=books))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--include-baseline", action="store_true")
    parser.add_argument("--sync-experts", action="store_true")
    parser.add_argument("--resume", action="store_true", help="retry transient worker outages with backoff")
    options = parser.parse_args()
    root = options.directory.resolve()
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    try:
        if options.sync_experts:
            sync_experts(root, force=True)
        else:
            attempts = 0
            while True:
                before = (root/"status.json").stat().st_mtime_ns if (root/"status.json").exists() else 0
                try:
                    run(root, options.include_baseline)
                    break
                except (RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
                    if not options.resume or (root/"PAUSE").exists():
                        raise
                    if (root/"status.json").exists() and (root/"status.json").stat().st_mtime_ns != before:
                        attempts = 0
                    attempts += 1
                    delay = min(1800, 30 * 2**min(attempts-1, 6))
                    log("retry after",delay,"seconds",type(exc).__name__)
                    time.sleep(delay)
                    if (root/"PAUSE").exists():
                        break
    except Exception as exc:
        log("STOP", type(exc).__name__, str(exc)[-400:])
        raise
