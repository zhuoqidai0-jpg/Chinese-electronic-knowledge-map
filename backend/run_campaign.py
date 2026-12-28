"""Run from a private directory. Preserve each response before acknowledging a lease."""
import argparse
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


def run(root):
    books = read(root/"books.json")
    if len(set(books)) != 25 or len(books) != 25:
        raise ValueError("expected 25 unique books")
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
    if os.getenv("ELECTRO_PDFS"):
        for path in sorted((root/"review").glob("*.json"),key=lambda p:p.stat().st_mtime):
            if (root/"PAUSE").exists():
                return
            if not (root/"screened"/path.name).exists():
                screen_one(path)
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
        if (root/"PAUSE").exists():
            log("paused")
            return
    log("completed",server("status",books=books))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    root = parser.parse_args().directory.resolve()
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    try:
        run(root)
    except Exception as exc:
        log("STOP", type(exc).__name__, str(exc)[-400:])
        raise
