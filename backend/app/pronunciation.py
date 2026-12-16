"""Fill missing readings without replacing dictionary or reviewed pronunciations."""
import re
from datetime import datetime, timezone
from .corpus import add, connect, dump, rows, uid


def reading(name):
    from pypinyin import lazy_pinyin, Style
    overrides = {"相": "xiàng", "载": "zài", "率": "lǜ"}
    parts = []
    for part in re.split(r"(一相|[UVWuvw]相|三相|单相|两相|相位|相电流|相电压|负载|功率|频率)", name):
        if not part:
            continue
        syllables = lazy_pinyin(part, style=Style.TONE, errors=lambda s: [s.strip()])
        if re.fullmatch(r"一相|[UVWuvw]相|三相|单相|两相|相位|相电流|相电压|负载|功率|频率", part):
            syllables = [overrides.get(c, s) for c, s in zip(part, syllables)]
        parts.extend(syllables)
    return " ".join(filter(None, parts)) or name


def fill(node):
    if (node.get("pinyin") or "").strip():
        return False
    node["pinyin"] = reading(node["name"])
    node["pinyin_source"] = "auto" if re.search("[一-鿿]", node["name"]) else "symbol"
    return True


def backfill():
    with connect() as run:
        count = 0
        stamp = datetime.now(timezone.utc).isoformat()
        for n in rows(run, "node"):
            old = n.copy()
            if not fill(n):
                continue
            n["version"] = n.get("version", 0) + 1
            if run("update records set body=? where kind='node' and id=? and body=?",
                   (dump(n), n["id"], dump(old))).rowcount != 1:
                raise RuntimeError("Concurrent edit or noncanonical record: " + n["id"])
            add(run, "audit", dict(id=stamp + uid(n["id"]), kind="node", reason="补充拼音",
                                  old=old, new=n))
            count += 1
        return count


if __name__ == "__main__":
    print(backfill())
