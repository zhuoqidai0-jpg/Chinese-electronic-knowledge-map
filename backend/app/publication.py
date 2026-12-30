"""Publish final statements as a separate, reversible layer over immutable passages."""
import argparse
import os
from collections import Counter
from datetime import datetime, timezone

from .corpus import add, connect, dump, fetch, json, rows
from .data_processing import VERSION, digest, evidence_hash, queue
from .exercises import problem


def guard_records(run):
    # Hold publication and source metadata stable from validation until commit.
    if os.getenv("DATABASE_URL"):
        run("lock table records in share row exclusive mode")
    else:
        run("begin immediate")


def fingerprint(source):
    return digest(VERSION + "\n" + source["text"].replace("\r\n", "\n").strip())


def active_records(run, sources):
    for item in rows(run, "knowledge"):
        source = sources.get(item["ref"])
        if (source and source["active"] and not problem(source)
                and fingerprint(source) == item["job"]
                and (source["book"], source["page"]) == (item["book"], item["page"])):
            yield item


def withdrawn_ids(run):
    # After an explicit withdrawal, only a fresh expert preview may republish.
    return {key.partition("/")[2] for (key,) in run(
        "select id from records where kind='knowledge_archive'")}


def prepare(db, book, sources, run=None):
    # Expert referrals and online sign-offs require a separate explicit selection.
    # A whole-book CLI publication must never bypass the expert workflow.
    withdrawn = withdrawn_ids(run) if run else set()
    result = []
    for r in db.execute("""
        select i.*,m.verdict,m.statement,m.basis,m.source,m.evidence_hash
        from items i left join machine_reviews m on i.id=m.item
        where not exists(select 1 from expert_issues x where x.item=i.id)
          and not exists(select 1 from expert_reviews h where h.item=i.id)
          and exists(select 1 from evidence e join sources s using(job)
                     where e.item=i.id and s.book=?) order by i.id""", (book,)):
        key = r["id"]
        if key in withdrawn:
            continue
        human = r["state"] != "pending"
        if human:
            if r["state"] not in ("approved", "corrected"):
                continue
            # Ordinary approval notes may be reasons, not publishable content.
            text = r["note"].strip()
            if text.startswith("批注 ") and " · " in text:
                text = text.split(" · ", 1)[1].removesuffix("去掉误混入的 NI。")
            elif r["state"] == "approved":
                raise ValueError("supply an explicit final statement for " + key)
        else:
            if r["verdict"] not in ("保留", "校正"):
                continue
            if r["evidence_hash"] != evidence_hash(db, key):
                raise ValueError("stale review " + key)
            text = r["statement"].strip()
        refs = db.execute("""
            select distinct s.id,s.job,s.page from evidence e join sources s using(job)
            where e.item=? and s.book=? and s.exercise=0 order by s.page,s.id""",
            (key, book)).fetchall()
        ref = next((x for x in refs if x["id"] == r["source"]), None)
        if human and not r["source"] and refs:
            ref = refs[0]
        s = sources.get(ref["id"]) if ref else None
        if (not text or not s or not s["active"] or problem(s)
                or (s["book"], s["page"]) != (book, ref["page"])
                or fingerprint(s) != ref["job"]):
            raise ValueError("invalid source " + key)
        body = json.loads(r["body"])
        result.append(dict(id=key, book=book, page=s["page"], ref=s["id"], job=ref["job"],
                           text=text, category=body["kind"], model=body["model"],
                           review=r["state"] if human else r["verdict"],
                           basis=r["note"] if human else r["basis"]))
    return result


def publish(run, records, apply=None):
    batch = digest(dump(records))
    print(batch, len(records), dict(Counter(r["review"] for r in records)))
    if not apply:
        return
    if apply != batch or not records:
        raise ValueError("preview mismatch")
    withdrawn = withdrawn_ids(run)
    inserted = 0
    for record in records:
        if record["id"] in withdrawn and not record.get("approval"):
            raise ValueError("withdrawn item requires expert review " + record["id"])
        item = dict(record, batch=batch)
        old = fetch(run, "knowledge", item["id"])
        if old:
            if old != dict(item, batch=old["batch"]):
                raise ValueError("publication conflict " + item["id"])
            continue
        run("insert into records values(?,?,?)", ("knowledge", item["id"], dump(item)))
        inserted += 1
    if inserted:
        audit(run, batch, inserted)


def audit(run, batch, delta, **details):
    event = datetime.now(timezone.utc).isoformat()
    add(run, "audit", dict(id=event, kind="knowledge",
                           reason="publish" if delta > 0 else "withdraw", batch=batch,
                           delta=delta, **details))
    return event


def withdraw(run, batch, note="", key=None):
    selected = [r for r in rows(run, "knowledge")
                if r["batch"] == batch and (key is None or r["id"] == key)]
    if not selected:
        raise ValueError("unknown batch")
    event = audit(run, batch, -len(selected), note=note, item=key,
                  archive_kind="knowledge_archive")
    # Avoid putting thousands of statements into an audit row returned in lists.
    # Archive and deletion share one transaction. Readers only load 'knowledge'.
    for r in selected:
        archive = dict(id=event + "/" + r["id"], event=event, item=r["id"], previous=r)
        run("insert into records values(?,?,?)", ("knowledge_archive", archive["id"], dump(archive)))
        run("delete from records where kind='knowledge' and id=?", (r["id"],))


def catalog(run, sources, nodes):
    # A mention is a text match, never a new technical assertion.
    names = Counter(n["name"] for n in nodes.values() if not n.get("lexical"))
    unique = {n["name"]: n["id"] for n in nodes.values()
              if not n.get("lexical") and names[n["name"]] == 1 and len(n["name"]) >= 2}
    prefixes = {}
    for name in unique:
        prefixes.setdefault(name[:2], []).append(name)
    result = []
    for item in active_records(run, sources):
        text = item["text"]
        mentions = set()
        for i in range(len(text)-1):
            for name in prefixes.get(text[i:i+2], ()):
                if text.startswith(name, i):
                    mentions.add(unique[name])
        label = "人工复核" if item["review"] in ("approved", "corrected") else "机器复核"
        if item["category"] == "译名":
            label += " · 建议译名"
        result.append(dict(id=item["id"], text=text, ref=item["ref"], label=label,
                           page=item["page"], book=item["book"], mentions=sorted(mentions)))
    return sorted(result, key=lambda x: (x["book"], x["page"], x["id"]))


def select(records, query, names):
    grams = {query[i:i+2] for i in range(len(query)-1)}
    hits = {}
    intent = next((w for w in ("原理", "组成", "分类", "结构", "参数") if w in query), None)
    for item in records:
        text = item["text"].lower()
        exact = len(query) >= 2 and query in text
        if intent and intent not in text:
            continue
        if names and not exact and not any(n in text for n in names):
            continue
        score = sum(g in text for g in grams)
        if not exact and (score < 3 or score * 2 < len(grams)):
            continue
        if "二极管" in query and "二极管" not in text:
            continue
        rank = (exact, score, text.startswith(tuple(names)), -len(text))
        hits.setdefault(text, (rank, item))
    return [x[1] for x in sorted(hits.values(), key=lambda x: x[0], reverse=True)[:3]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--book")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--apply")
    group.add_argument("--withdraw")
    args = parser.parse_args()
    with queue() as db, connect() as run:
        if args.apply or args.withdraw:
            guard_records(run)
        if args.withdraw:
            withdraw(run, args.withdraw)
        elif args.book:
            prepared = prepare(db, args.book, {s["id"]: s for s in rows(run, "source")}, run)
            publish(run, prepared, args.apply)
        else:
            parser.error("specify --book or --withdraw")


if __name__ == "__main__":
    main()
