"""Private expert review. Import never decides or publishes."""
import json
import os
import re
import secrets
import sys
import time
from collections import defaultdict
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import data_processing as dp
from . import publication
from .corpus import connect, dump, fetch, rows
from .exercises import problem

LIMIT = 20
Key = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Stage = Literal["expert", "pending", "ready", "rejected", "published", "all"]


class Decision(BaseModel):
    key: Key
    version: Key
    state: Literal["approved", "corrected", "rejected"]
    statement: str = Field(default="", max_length=3000)
    source: str = Field(default="", max_length=256)
    note: str = Field(min_length=1, max_length=1000)
    reviewer: str = Field(default="", max_length=60)


class Publish(BaseModel):
    keys: list[Key] = Field(min_length=1, max_length=50)
    confirm: Key | None = None


class Withdraw(BaseModel):
    batch: Key
    key: Key | None = None
    confirm: Key | None = None
    note: str = Field(default="", max_length=1000)


def import_issues(db, entries):
    """Reconcile with actual extraction receipts. Replays cannot overwrite decisions."""
    added = 0
    for entry in entries:
        review = entry["review"]
        if review["status"] != "专家复核":
            raise ValueError("only unresolved expert questions are accepted")
        job, book, page = (entry[k] for k in ("job", "book", "page"))
        job_row = db.execute("""select j.passage from jobs j join sources s on s.job=j.id
            where j.id=? and j.state='done' and s.book=? and s.page=? and not s.exercise""",
            (job, book, page)).fetchone()
        if not job_row:
            raise ValueError("unknown source or incomplete job: " + job)
        key, body, quote = dp.validated(entry["item"], job_row["passage"])
        if not db.execute("""select 1 from evidence e join items i on i.id=e.item
                where e.item=? and e.job=? and e.quote=?""", (key, job, quote)).fetchone():
            raise ValueError("unmatched candidate: " + key)
        details = {field: review[field].strip() for field in ("question", "answer", "basis")}
        if not all(details.values()):
            raise ValueError("incomplete expert question")
        identity = dp.digest(dump([job, body["subject"], quote]))
        issue = dict(book=book, page=page, quote=quote, job=job, **details)
        added += db.execute("insert or ignore into expert_issues values(?,?,?)",
                            (identity, key, dump(issue))).rowcount
    return dict(added=added, unchanged=len(entries)-added)


def issues_for(db, key):
    return [json.loads(r[0]) for r in db.execute(
        "select body from expert_issues where item=? order by id", (key,))]


def evidence(db, run, key):
    result = []
    for r in db.execute("""select s.id,s.book,s.page,s.job,e.quote from evidence e
            join sources s using(job) where e.item=? and not s.exercise
            order by s.book,s.page,s.id,e.quote""", (key,)):
        src = fetch(run, "source", r["id"]) or {}
        valid = bool(src.get("active") and not problem(src)
                     and (src["book"], src["page"]) == (r["book"], r["page"])
                     and publication.fingerprint(src) == r["job"])
        fields = {k: src.get(k) for k in (
            "chapter", "edition", "publisher", "year", "authors", "isbn", "title",
            "printed_page", "source_file", "chapter_basis", "chapter_verified",
            "book_sha256", "bibliography_basis", "version", "text")}
        result.append(dict(r, **fields, valid=valid))
    return result


def image_for(source, issues):
    # No client-controlled filename. Bind the page to the original private referral.
    page = source["page"]
    if not source["valid"] or type(page) is not int or page < 1:
        return None
    if not any(all(x[k] == source[k] for k in ("book", "page", "job", "quote")) for x in issues):
        return None
    prefix = source["id"].split("-", 1)[0]
    if not re.fullmatch(r"[a-f0-9]{10}(?:[a-f0-9]{6})?", prefix):
        return None
    if not source["id"].startswith(f"{prefix}-{page}-"):
        return None
    if source.get("book_sha256") and not source["book_sha256"].startswith(prefix):
        return None
    path = dp.DATA.parent / "expert_pages" / f"{prefix}-{page}.jpg"
    if path.is_file() and not path.is_symlink():
        return path
    return None


def signoff(db, key):
    return db.execute("""select h.* from expert_reviews h join items i
        on i.id=h.item and i.decided=h.at where i.id=?""", (key,)).fetchone()


def history(db, key):
    return [dict(h) for h in db.execute("""select d.at,d.state,d.note,
        coalesce(h.statement,'') as statement,coalesce(h.reviewer,'') as reviewer,
        coalesce(h.source,'') as source from decisions d left join expert_reviews h
        on h.item=d.item and h.at=d.at where d.item=? order by d.at desc""", (key,))]


def candidate(db, run, key):
    r = db.execute("select * from items where id=?", (key,)).fetchone()
    if not r:
        raise HTTPException(404, "未找到候选，请刷新列表")
    saved = signoff(db, key)
    machine = db.execute("select * from machine_reviews where item=?", (key,)).fetchone()
    published = fetch(run, "knowledge", key)
    expert = issues_for(db, key)
    sources = evidence(db, run, key)
    basis = dp.digest(dump([sources, expert]))
    for s in sources:
        s["has_image"] = image_for(s, expert) is not None
    stale = bool(saved and saved["basis_hash"] != basis)
    ready = bool(saved and not published and not stale and r["state"] in ("approved", "corrected"))
    version = dp.digest(dump([dict(r), basis, dict(machine) if machine else None, published]))
    return dict(id=key, **json.loads(r["body"]), state=r["state"], note=r["note"] or "",
                statement=saved["statement"] if saved else "",
                reviewer=saved["reviewer"] if saved else "",
                source=saved["source"] if saved else "",
                machine=dict(machine) if machine else None, expert=expert, sources=sources,
                history=history(db, key), published=published, version=version,
                ready=ready, stale=stale, basis_hash=basis)


def listing(db, run, state="expert", book="", q="", offset=0):
    """Apply book and text filters before status totals and pagination."""
    books = [r[0] for r in db.execute("select distinct book from sources order by book")]
    published = {r[0] for r in run("select id from records where kind='knowledge'")}
    where, args = [dp.ACTIVE], []
    if book:
        where.append("""exists(select 1 from evidence e join sources s using(job)
                       where e.item=i.id and s.book=?)""")
        args.append(book)
    if q.strip():
        where.append("""(instr(lower(i.id || i.body || coalesce(i.note,'') ||
            coalesce(h.statement,'') || coalesce(h.reviewer,'')), lower(?))
            or exists(select 1 from expert_issues x where x.item=i.id and instr(lower(x.body),lower(?))))""")
        args.extend([q.strip(), q.strip()])
    candidates = db.execute(f"""select i.id,i.state,h.basis_hash,
        exists(select 1 from expert_issues x where x.item=i.id) as expert
        from items i left join expert_reviews h on h.item=i.id and h.at=i.decided
        where {" and ".join(where)} order by i.rowid""", args)
    counts = dict.fromkeys(("expert", "pending", "ready", "rejected", "published", "all"), 0)
    keys = []
    for r in candidates:
        key = r["id"]
        stale = False
        if r["basis_hash"]:
            stale = dp.digest(dump([evidence(db, run, key), issues_for(db, key)])) != r["basis_hash"]
        if key in published:
            stage = "published"
        elif r["state"] == "rejected" and not stale:
            stage = "rejected"
        elif r["basis_hash"] and not stale:
            stage = "ready"
        else:
            stage = "pending"
        # A later referral still needs an expert, even for a legacy publication.
        waiting = bool(r["expert"] and (not r["basis_hash"] or stale))
        counts[stage] += 1
        counts["all"] += 1
        counts["expert"] += int(waiting)
        if state in (stage, "all") or state == "expert" and waiting:
            keys.append(key)
    return dict(items=[candidate(db, run, key) for key in keys[offset:offset + LIMIT]],
                total=len(keys), offset=offset, limit=LIMIT, counts=counts, books=books)


def decide(db, run, change):
    record = candidate(db, run, change.key)
    if record["version"] != change.version:
        raise HTTPException(409, "复核内容或证据已变更，请刷新后再核对")
    if record["published"]:
        raise HTTPException(409, "已发布记录须先核对并撤回原稿")
    note = change.note.strip()
    if not note:
        raise HTTPException(422, "请填写复核理由")
    source, statement = "", ""
    if change.state != "rejected":
        source, statement = change.source.strip(), change.statement.strip()
        if not statement or not any(s["valid"] and s["id"] == source for s in record["sources"]):
            raise HTTPException(422, "请填写明确终稿并选择仍然有效的教材出处")
    now = time.time()
    db.execute("update items set state=?,note=?,decided=? where id=?",
               (change.state, note, now, change.key))
    db.execute("insert into decisions values(?,?,?,?)", (change.key, change.state, note, now))
    db.execute("insert into expert_reviews values(?,?,?,?,?,?)",
               (change.key, now, statement, source, record["basis_hash"], change.reviewer.strip()))
    return dict(saved=True)


def event_times(run, published_only=False):
    return {a["batch"]: a["id"] for a in rows(run, "audit")
            if a.get("kind") == "knowledge" and a.get("batch")
            and (not published_only or a.get("reason") == "publish")}


def batches(run, offset=0):
    times = event_times(run, published_only=True)
    groups = defaultdict(list)
    for item in rows(run, "knowledge"):
        groups[item["batch"]].append(item["book"])
    keys = sorted(groups, key=lambda b: times.get(b, ""), reverse=True)
    return dict(total=len(keys), limit=LIMIT, offset=offset,
                items=[dict(batch=b, count=len(groups[b]), books=sorted(set(groups[b])),
                            at=datetime.fromisoformat(times[b]).timestamp() if b in times else None)
                       for b in keys[offset:offset+LIMIT]])


def confirmation(run, action, batch, records, confirm):
    # Include the audit generation so a withdrawn/re-published batch cannot be
    # changed with an old preview even when all published text is identical.
    events = event_times(run)
    # Another reviewer can publish and withdraw the same item in a different batch.
    generation = max(events.values(), default=None) if action == "publish" else events.get(batch)
    token = dp.digest(dump([action, batch, generation, records]))
    if confirm is not None and token != confirm:
        raise HTTPException(409, "预览已过期，请重新核对明细和数量")
    return dict(token=token, batch=batch, count=len(records), items=records, applied=confirm is not None)


def publish(db, run, change):
    if len(change.keys) != len(set(change.keys)):
        raise HTTPException(422, "同一终稿不能重复选取")
    records = []
    for key in sorted(change.keys):
        item = candidate(db, run, key)
        if not item["ready"]:
            raise HTTPException(409, "含有未定稿、已发布或证据已变化的候选，请刷新")
        ref = next((s for s in item["sources"] if s["id"] == item["source"] and s["valid"]), None)
        if not ref or not item["statement"].strip():
            raise HTTPException(409, "终稿缺失或出处已失效，请重新复核")
        records.append(dict(id=key, book=ref["book"], page=ref["page"], ref=ref["id"],
                            job=ref["job"], text=item["statement"], category=item["kind"],
                            model=item["model"], review=item["state"], basis=item["note"],
                            reviewer=item["reviewer"], approval=item["version"]))
    batch = dp.digest(dump(records))
    result = confirmation(run, "publish", batch, records, change.confirm)
    if result["applied"]:
        publication.publish(run, records, batch)
    return result


def withdraw(run, change):
    records = [r for r in rows(run, "knowledge") if r["batch"] == change.batch
               and (change.key is None or r["id"] == change.key)]
    if not records:
        raise HTTPException(409, "记录不属于该批次或已经撤回")
    action = "withdraw-one" if change.key else "withdraw"
    result = confirmation(run, action, change.batch, records, change.confirm)
    if result["applied"]:
        if not change.note.strip():
            raise HTTPException(422, "请填写撤回原因")
        publication.withdraw(run, change.batch, note=change.note.strip(), key=change.key)
    return result


def guard_records(run):
    # Hold publication and source metadata stable from validation until commit.
    if os.getenv("DATABASE_URL"):
        run("lock table records in share row exclusive mode")
    else:
        run("begin immediate")


def expert_router(admin, lock):
    def authorize(authorization: str = Header(""), x_expert_key: str = Header("")):
        # Keep the browser's HTTP Basic header intact behind the reader gateway.
        # The separate key is accepted on this router only, never on admin APIs.
        if not x_expert_key:
            return admin(authorization)
        key = os.getenv("EXPERT_TOKEN", "")
        if not key.startswith("ex_") or not secrets.compare_digest(
                key.encode(), x_expert_key.encode()):
            raise HTTPException(403, "请检查专家密钥")

    router = APIRouter(prefix="/api/processing/expert", dependencies=[Depends(authorize)])

    @router.get("")
    def experts(state: Stage = "expert", book: str = Query("", max_length=256),
                q: str = Query("", max_length=256), offset: int = Query(0, ge=0)):
        with dp.queue() as db, connect() as run:
            return listing(db, run, state, book, q, offset)

    @router.post("/decision")
    def expert_decision(change: Decision):
        with lock, dp.queue() as db, connect() as run:
            guard_records(run)
            return decide(db, run, change)

    @router.get("/{key}/page/{source_id}")
    def expert_page(key: Key, source_id: str):
        with dp.queue() as db, connect() as run:
            referral = issues_for(db, key)
            for s in evidence(db, run, key):
                if s["id"] == source_id and (path := image_for(s, referral)):
                    return FileResponse(path, media_type="image/jpeg", headers={
                        "Cache-Control": "private, no-store",
                        "X-Content-Type-Options": "nosniff",
                    })
        raise HTTPException(404, "该疑点暂无可查原页")

    @router.post("/publish")
    def expert_publish(change: Publish):
        with lock, dp.queue() as db, connect() as run:
            guard_records(run)
            return publish(db, run, change)

    @router.get("/batches")
    def expert_batches(offset: int = Query(0, ge=0)):
        with connect() as run:
            return batches(run, offset)

    @router.post("/withdraw")
    def expert_withdraw(change: Withdraw):
        with lock, connect() as run:
            guard_records(run)
            return withdraw(run, change)

    return router


if __name__ == "__main__":
    entries = json.load(sys.stdin.buffer)["entries"]
    with dp.queue() as db:
        result = import_issues(db, entries)
    print(dump(result))
