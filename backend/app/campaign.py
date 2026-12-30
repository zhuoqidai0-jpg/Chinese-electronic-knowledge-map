"""Serial, book-scoped Astra queue operations. Only the SSH operator can invoke these."""
import json
import sys
import time
from . import data_processing as dp


def report(db, books):
    marks = ",".join("?" for _ in books)
    rows = db.execute(f"""select distinct job, j.state from sources s
         join jobs j on s.job=j.id where s.book in ({marks})""", books)
    counts = {}
    for job, state in rows:
        counts[state] = counts.get(state, 0) + 1
    return counts


def dispatch(db, action, args):
    db.execute("""create table if not exists campaign_receipts(
        token text primary key, body text not null)""")
    dp.reclaim(db)
    if action == "books":
        return [r[0] for r in db.execute("select distinct book from sources order by book")]
    if action == "claim":
        if db.execute("select 1 from jobs where state='running'").fetchone():
            return dict(busy=True)
        batch = dp.claim(db, limit=8, book=args["book"])
        if any(p["book"] != args["book"] for p in batch["passages"]):
            raise ValueError("exact title required")
        return batch
    if action == "status":
        return report(db, args["books"])
    if action == "finish":
        token = args["token"]
        old = db.execute("select body from campaign_receipts where token=?", (token,)).fetchone()
        if old:
            return json.loads(old[0])
        leased = [r[0] for r in db.execute("select id from jobs where token=?", (token,))]
        if not leased:
            if args.get("error"):
                # A sleeping client may wake after its jobs have been reclaimed.
                # Never touch a newer lease or acknowledge unsaved model output.
                return dict(expired=True)
            raise ValueError("expired lease")
        if args.get("error"):
            # Transport/model outages are not evidence failures. Do not burn an attempt.
            db.execute("""update jobs set state='queued',token=null,expires=null,
                attempts=attempts-1,error=? where token=?""",(args["error"][:120],token))
        else:
            dp.finish(db, token, args["results"])
        states = {key: list(db.execute("select state,error from jobs where id=?",(key,)).fetchone())
                  for key in leased}
        body = dict(states=states, at=time.time())
        db.execute("insert into campaign_receipts values(?,?)", (token, json.dumps(body)))
        return body
    raise ValueError("unknown operation")


if __name__ == "__main__":
    with dp.queue() as db:
        result = dispatch(db, sys.argv[1], json.load(sys.stdin))
    print(json.dumps(result))
