"""Private SSH import of individual pages cited by a screened expert issue."""
import base64
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from .corpus import DATA, connect, fetch
from .data_processing import queue
from .publication import fingerprint


def save(db, run, data, folder):
    book, page, sha = data["book"], data["page"], data["sha256"]
    if not re.fullmatch("[a-f0-9]{64}", sha) or type(page) is not int or page < 1:
        raise ValueError("invalid PDF identity")
    raw = base64.b64decode(data["jpeg"], validate=True)
    if not raw.startswith(b"\xff\xd8\xff") or not raw.endswith(b"\xff\xd9") or len(raw) > 8_000_000:
        raise ValueError("invalid page image")
    refs = db.execute("""select s.id,s.job,x.body from sources s join evidence e using(job)
        join expert_issues x on x.item=e.item where s.book=? and s.page=? and not s.exercise""",
        (book, page))
    for key, job, issue in refs:
        r = json.loads(issue)
        prefix = key.split("-")[0]
        if (r["book"], r["page"], r["job"]) != (book, page, job) or prefix not in (sha[:10], sha[:16]):
            continue
        src = fetch(run, "source", key)
        if (not src or not src["active"] or src.get("book_sha256", sha) != sha
                or (src["book"], src["page"]) != (book, page) or fingerprint(src) != job):
            continue
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = folder / f"{prefix}-{page}.jpg"
        if target.exists():
            return False
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
            f.write(raw)
        os.replace(f.name, target)
        return True
    raise ValueError("no matching expert evidence")


if __name__ == "__main__":
    data = json.load(sys.stdin.buffer)
    with queue() as db, connect() as run:
        count = sum(save(db, run, page, DATA.parent / "expert_pages") for page in data)
    print("expert pages added", count)
