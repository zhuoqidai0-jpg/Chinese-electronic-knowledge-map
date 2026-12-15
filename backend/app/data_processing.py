"""Durable extraction queue. Only the review queue receives machine output."""
import hashlib
import json
import re
import secrets
import sqlite3
import sys
import time
import unicodedata
from contextlib import contextmanager

from .corpus import DATA, connect, dump, rows
from .exercises import problem
from .pronunciation import reading

MODEL = "gpt-6.3-astra"
VERSION = MODEL + "/1"
LEASE = 900
SCHEMA = """
create table if not exists jobs (
 id text primary key, passage text not null, state text default 'queued',
 token text, expires real, attempts integer default 0, error text, finished real);
create index if not exists status_idx on jobs(state,expires);
create table if not exists sources (
 id text primary key, book text, page integer, job text, exercise integer);
create index if not exists source_idx on sources(job);
create table if not exists items (
 id text primary key, body text, state text default 'pending', note text, decided real);
create table if not exists evidence (
 item text, job text, quote text, primary key(item,job,quote));
create index if not exists evidence_idx on evidence(job);
create table if not exists decisions (
 item text, state text, note text, at real);
"""


@contextmanager
def queue(path=None):
    db = sqlite3.connect(path or DATA / "processing.sqlite", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        db.executescript(SCHEMA)
        with db:
            db.execute("begin immediate")
            yield db
    finally:
        db.close()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def sync(db, records):
    # Replace only the active source map. Historic jobs/decisions remain resumable.
    db.execute("delete from sources")
    for s in records:
        if not s.get("active") or not s["text"].strip():
            continue
        text = s["text"].replace("\r\n", "\n").strip()
        exercise = problem(s)
        job = None if exercise else digest(VERSION + "\n" + text)
        if job:
            db.execute("insert or ignore into jobs(id,passage) values(?,?)", (job, text))
        db.execute("insert into sources values(?,?,?,?,?)",
                   (s["id"], s["book"], s["page"], job, exercise))


def reclaim(db):
    db.execute("""update jobs set state=case when attempts>=3 then 'failed' else 'queued' end,
                  token=null,error='lease expired' where state='running' and expires<=?""", (time.time(),))


def claim(db, limit=8, book="", start=1):
    if not 1 <= limit <= 32:
        raise ValueError("batch size must be 1..32")
    reclaim(db)
    token = secrets.token_hex(16)
    batch = db.execute("""select j.id,j.passage,s.book,s.page from sources s join jobs j on s.job=j.id
        where j.state='queued' and instr(s.book,?)>0 and s.page>=?
        group by j.id order by s.book,s.page,s.id limit ?""", (book, start, limit)).fetchall()
    db.executemany("""update jobs set state='running',token=?,expires=?,attempts=attempts+1
        where id=?""", [(token, time.time()+LEASE, r["id"]) for r in batch])
    return dict(token=token, passages=[dict(r) for r in batch])


def canonical(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def validated(raw, passage):
    kind = raw["kind"]
    if kind not in ("定义", "译名", "关系", "疑点"):
        raise ValueError("invalid type")
    fields = {k:canonical(raw[k]) for k in ("subject","predicate","value","condition","quote")}
    quote = fields.pop("quote")
    compact = lambda s: re.sub(r"\s+", "", s)
    if not quote or compact(quote) not in compact(passage) or not fields["value"]:
        raise ValueError("missing evidence")
    if not fields["subject"] or compact(fields["subject"]) not in compact(quote):
        raise ValueError("subject not in excerpt")
    if kind == "关系":
        if not fields["predicate"] or compact(fields["value"]) not in compact(quote):
            raise ValueError("invalid relation")
    else:
        fields["predicate"] = ""
    identity = digest(dump([kind, *fields.values()]))
    return identity, dict(kind=kind, **fields, pinyin=reading(fields["subject"]), model=MODEL), quote


def finish(db, token, results, error=""):
    leased = list(db.execute("select * from jobs where state='running' and token=? and expires>?",
                             (token,time.time())))
    if not leased:
        raise ValueError("invalid or expired lease")
    for r in leased:
        try:
            if error:
                raise ValueError(error[:160])
            group = results[r["id"]]
            if not isinstance(group,list):
                raise ValueError("missing items")
            candidates = [validated(item,r["passage"]) for item in group]
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            db.execute("""update jobs set state=?,token=null,error=? where id=?""",
                       ("failed" if r["attempts"]>=3 else "queued",str(exc)[:160],r["id"]))
            continue
        for key, body, quote in candidates:
            db.execute("insert or ignore into items(id,body) values(?,?)",(key,dump(body)))
            db.execute("insert or ignore into evidence values(?,?,?)",(key,r["id"],quote))
        db.execute("update jobs set state='done',token=null,error=null,finished=? where id=?",
                   (time.time(),r["id"]))


ACTIVE = "exists(select 1 from evidence e join sources s on e.job=s.job where e.item=i.id)"


def status(db):
    reclaim(db)
    jobs = dict(db.execute("""select state,count(*) from jobs where id in
        (select job from sources) group by state"""))
    items = dict(db.execute(f"select state,count(*) from items i where {ACTIVE} group by state"))
    n, practice = db.execute("select count(*),coalesce(sum(exercise),0) from sources").fetchone()
    total = sum(jobs.values())
    return dict(sources=n, exercises=practice, duplicates=n-practice-total, total=total,
                jobs=jobs, items=items, percent=round(100*jobs.get("done",0)/total,3) if total else 0)


def review(db, state="pending", offset=0):
    items = []
    for r in db.execute(f"select * from items i where state=? and {ACTIVE} order by rowid limit 20 offset ?",
                        (state,offset)):
        sources = db.execute("""select s.id,s.book,s.page,e.quote from evidence e join sources s
            on s.job=e.job where e.item=? order by s.book,s.page""",(r["id"],))
        items.append(dict(id=r["id"], **json.loads(r["body"]), note=r["note"],
                          sources=[dict(s) for s in sources]))
    return dict(progress=status(db), items=items)


def decide(db, key, state, note):
    if state not in ("approved","rejected") or not note.strip():
        raise ValueError("decision and reason required")
    at = time.time()
    if not db.execute(f"""update items as i set state=?,note=?,decided=?
        where id=? and state='pending' and {ACTIVE}""",(state,note,at,key)).rowcount:
        raise ValueError("stale review")
    db.execute("insert into decisions values(?,?,?,?)",(key,state,note,at))


def main():
    action = sys.argv[1]
    if action == "sync":
        with connect() as run:
            records = rows(run,"source")
    with queue() as db:
        if action == "sync":
            sync(db,records)
        elif action == "retry":
            db.execute("update jobs set state='queued',attempts=0 where state='failed'")
        elif action == "claim":
            return claim(db,**json.load(sys.stdin))
        elif action == "finish":
            finish(db,**json.load(sys.stdin))
        elif action == "review":
            return review(db)
        elif action != "status":
            raise ValueError(action)
        return status(db)


if __name__ == "__main__":
    print(dump(main()))
