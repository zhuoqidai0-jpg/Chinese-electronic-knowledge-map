"""Preserve problem references without asserting them as textbook facts."""

import re
from .corpus import connect, rows, dump, add, uid


def problem(s):
    text = s["text"].replace("\n", "")
    return bool(
        s.get("exercise")
        or re.search(
            r"试求|试计算|试画|试问|试分析|试说明|求下列|试分别|求出下列|试作|试写出|试证明|试判断|求解下列|练习题|思考题|选择题|填空题|习题[一二三四五六七八九十\d]",
            text,
        )
    )


def classify():
    with connect() as run:
        src = {s["id"]: s for s in rows(run, "source")}
        count = 0
        for e in rows(run, "edge"):
            if not e["active"] or e["rel"] == "习题关联" or e["verified"]:
                continue
            exercises = [i for i in e["refs"] if i in src and problem(src[i])]
            if not exercises:
                continue
            old = e.copy()
            remaining = [i for i in e["refs"] if i not in exercises]
            if remaining:
                e["refs"] = remaining
            else:
                e.update(original_rel=e["rel"], rel="习题关联", exercise=True)
            e["version"] = e.get("version", 0) + 1
            run(
                "update records set body=? where kind='edge' and id=?",
                (dump(e), e["id"]),
            )
            add(
                run,
                "audit",
                dict(
                    id="2026-12-15-exercise-" + e["id"],
                    kind="edge",
                    reason="习题单列，不作为知识结论",
                    old=old,
                    new=e,
                ),
            )
            count += 1
        print("exercise updates", count)


if __name__ == "__main__":
    classify()
