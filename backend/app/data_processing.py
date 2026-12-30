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
create index if not exists source_jobs on sources(job);
create index if not exists source_idx on sources(job);
create table if not exists items (
 id text primary key, body text, state text default 'pending', note text, decided real);
create table if not exists evidence (
 item text, job text, quote text, primary key(item,job,quote));
create index if not exists evidence_idx on evidence(job);
create table if not exists machine_reviews (
 item text primary key, verdict text not null, statement text not null,
 basis text not null, source text not null, evidence_hash text not null,
 reviewed_at real not null);
create table if not exists decisions (
 item text, state text, note text, at real);
create table if not exists expert_issues (
 id text primary key, item text not null, body text not null);
create index if not exists expert_by_item on expert_issues(item);
create table if not exists expert_reviews (
 item text, at real, statement text not null, source text not null,
 basis_hash text not null, reviewer text not null, primary key(item,at));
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


    for row in list(db.execute("select item,evidence_hash from machine_reviews")):
        if evidence_hash(db,row["item"])!=row["evidence_hash"]:
            db.execute("delete from machine_reviews where item=?",(row["item"],))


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
            if not isinstance(group,list) or len(group) > 5:
                raise ValueError("expected 0 to 5 items")
            candidates = [validated(item,r["passage"]) for item in group]
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            db.execute("""update jobs set state=?,token=null,error=? where id=?""",
                       ("failed" if r["attempts"]>=3 else "queued",str(exc)[:160],r["id"]))
            continue
        for key, body, quote in candidates:
            db.execute("insert or ignore into items(id,body) values(?,?)",(key,dump(body)))
            if db.execute("insert or ignore into evidence values(?,?,?)",(key,r["id"],quote)).rowcount:
                db.execute("delete from machine_reviews where item=?", (key,))
        db.execute("update jobs set state='done',token=null,error=null,finished=? where id=?",
                   (time.time(),r["id"]))


ACTIVE = "exists(select 1 from evidence e join sources s on e.job=s.job where e.item=i.id)"


# Project model recommendations over the human queue without mutating decisions.
REVIEW_JOIN = """from items i left join machine_reviews m on i.id=m.item
    and exists(select 1 from evidence e join sources s on e.job=s.job
               where e.item=i.id and s.id=m.source)"""
BUCKET = """case when i.state!='pending' then i.state
                 when m.verdict='待定' then 'unclear'
                 when m.verdict='校正' then 'suggest_edit'
                 when m.verdict='保留' then 'suggest_keep'
                 when m.verdict='排除' then 'suggest_skip'
                 else 'pending' end"""


def evidence_hash(db,key):
    return digest(dump([list(row) for row in db.execute(
        """select s.id,s.job,e.quote from evidence e join sources s on s.job=e.job
           where e.item=? order by s.id,e.quote""",(key,))]))


def import_reviews(db, records):
    for row in records:
        key=row["item"]
        if row["verdict"] not in ("校正","保留","排除","待定") or not all(
            row[k].strip() for k in ("basis","statement","source")
        ):
            raise ValueError("invalid machine review")
        if not db.execute("""select 1 from items i join evidence e on i.id=e.item
            join sources s on s.job=e.job where i.id=? and i.state='pending' and s.id=?""",
            (key,row["source"])).fetchone() or evidence_hash(db,key)!=row["evidence_hash"]:
            raise ValueError("outdated evidence or human decision: "+key)
        db.execute("""insert into machine_reviews values(?,?,?,?,?,?,?)
            on conflict(item) do update set verdict=excluded.verdict,
            statement=excluded.statement,basis=excluded.basis,source=excluded.source,
            evidence_hash=excluded.evidence_hash,reviewed_at=excluded.reviewed_at""",
            (key,row["verdict"],row["statement"],row["basis"],row["source"],
             row["evidence_hash"],time.time()))


def status(db):
    reclaim(db)
    jobs = dict(db.execute("""select state,count(*) from jobs where id in
        (select job from sources) group by state"""))
    items = dict(db.execute(f"select {BUCKET},count(*) {REVIEW_JOIN} where {ACTIVE} group by 1"))
    n, practice = db.execute("select count(*),coalesce(sum(exercise),0) from sources").fetchone()
    total = sum(jobs.values())
    return dict(sources=n, exercises=practice, duplicates=n-practice-total, total=total,
                jobs=jobs, items=items, percent=round(100*jobs.get("done",0)/total,3) if total else 0)


def review(db, state="pending", offset=0):
    items = []
    for r in db.execute(f"select i.*,m.verdict,m.statement,m.basis,m.source {REVIEW_JOIN} where ({BUCKET})=? and {ACTIVE} order by i.rowid limit 20 offset ?",
                        (state,offset)):
        sources = db.execute("""select s.id,s.book,s.page,e.quote from evidence e join sources s
            on s.job=e.job where e.item=? order by s.book,s.page""",(r["id"],))
        items.append(dict(id=r["id"], **json.loads(r["body"]), note=r["note"],
                          machine={k:r[k] for k in ("verdict","statement","basis","source")} if r["verdict"] else None,
                          sources=[dict(s) for s in sources]))
    return dict(progress=status(db), items=items)


def decide(db, key, state, note):
    if state not in ("approved","rejected") or not note.strip():
        raise ValueError("decision and reason required")
    at = time.time()
    if not db.execute(f"""update items as i set state=?,note=?,decided=?
        where id=? and state='pending' and {ACTIVE}
        and not exists(select 1 from expert_issues x where x.item=i.id)""",
        (state,note,at,key)).rowcount:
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
