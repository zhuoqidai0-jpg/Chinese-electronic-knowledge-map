"""复算电语智图 9543037 的追加教材词频。仅使用 Python 标准库和指定项目代码。

python -B -X utf8 window_audit.py --backend Chinese-electronic-knowledge-map/backend --data data/out

输入为授权导出的 node.json 和 source.json 数组。全过程只读，校验用数据库在内存中。
"""

import argparse
from collections import defaultdict
from contextlib import closing, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import sys


# 固定影响筛选与计数的代码版本，允许不同平台的行尾。
MODULES = {
    "library.py": "465642354182afb9ba48141af72c977487c69c6b122cd544490e51c3acd55267",
    "exercises.py": "166256121bc428ff1d30c4100ba24a00866428f271bc44906a2c53b41ea25219",
    "corpus.py": "3acfef858f6e66137dc207d64427cec5db7a6149300c1a63c31f87b318382973",
}


def read_export(path):
    data = path.read_bytes()
    records = json.loads(data)
    if not isinstance(records, list) or len({r["id"] for r in records}) != len(records):
        raise ValueError(f"{path.name} 必须是带有唯一 id 的记录数组")
    return records, hashlib.sha256(data).hexdigest()[:12]


def recount(nodes, windows):
    prefixes = defaultdict(list)
    for n in nodes:
        for term in dict.fromkeys([n["name"], *n.get("aliases", "").split("|")]):
            if len(term) >= 2:
                prefixes[term[:2]].append((term, n["id"]))
    positions = defaultdict(set)
    refs = defaultdict(set)
    counts = defaultdict(int)
    for w in windows:
        text = w["text"]
        index = [i for i, c in enumerate(text) if c != "\n"]
        flat = text.replace("\n", "")
        for i in range(len(flat) - 1):
            # 在同一位置同时命中概念与其别名时，仅计一次。
            matched = set()
            for term, key in prefixes.get(flat[i:i + 2], ()):
                if not flat.startswith(term, i):
                    continue
                end = i + len(term)
                neighbors = (flat[i - 1:i] if i else "") + flat[end:end + 1]
                if term.isascii() and re.search(r"[a-zA-Z0-9_]", neighbors):
                    continue
                matched.add(key)
            for key in matched:
                counts[key] += 1
                positions[key].add((w["book"], w["page"], w["offset"] + index[i]))
                refs[key].add(w["id"])
    return counts, positions, refs


def verify(nodes, windows, positions, refs, link_terms):
    # 清空副本中的历史累计值，再用项目函数独立计算并逐概念核验。
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id))")
        clean = (dict(n, frequency=0, library_frequency=0, refs=[], library_refs=[]) for n in nodes)
        for kind, group in (("node", clean), ("source", windows)):
            db.executemany(
                "INSERT INTO records VALUES(?,?,?)",
                ((kind, x["id"], json.dumps(x, ensure_ascii=False)) for x in group),
            )
        with redirect_stdout(io.StringIO()):
            link_terms(db.execute)
        for key, body in db.execute("SELECT id,body FROM records WHERE kind='node'"):
            result = json.loads(body)
            count = len(positions.get(key, ()))
            if (result["library_frequency"] != count or result["frequency"] != count
                    or set(result["library_refs"]) != refs.get(key, set())):
                raise ValueError("复算与项目 link_terms 的频次或语段集合不一致")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", type=Path, required=True, help="9543037 的 backend 目录")
    parser.add_argument("--data", type=Path, required=True, help="node.json 和 source.json 所在目录")
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    for name, expected in MODULES.items():
        source = (args.backend / "app" / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(source).hexdigest() != expected:
            parser.error(f"{name} 与 9543037 的代码不一致，请使用论文对应版本")
    sys.path.insert(0, str(args.backend.resolve()))
    from app.exercises import problem
    from app.library import link_terms

    all_nodes, node_hash = read_export(args.data / "node.json")
    sources, source_hash = read_export(args.data / "source.json")
    nodes = [n for n in all_nodes if n["active"] and not n.get("lexical")]
    added = [s for s in sources if s.get("library") and s["active"]]
    windows = [s for s in added if not problem(s)]
    counts, positions, refs = recount(nodes, windows)
    verify(nodes, added, positions, refs, link_terms)
    before = sum(counts.values())
    after = sum(map(len, positions.values()))
    examples = [n["id"] for n in nodes if n["name"] == "变压器"]
    example = None
    if len(examples) == 1:
        key = examples[0]
        example = dict(window_hits=counts.get(key, 0), page_hits=len(positions.get(key, ())),
                       references=len(refs.get(key, ())))
    print(json.dumps({
        "sha256_prefix": {"node.json": node_hash, "source.json": source_hash},
        "total": {
            "active_additional_windows": len(added), "eligible_windows": len(windows),
            "concepts_with_hits": len(counts),
            "affected_concepts": sum(hits != len(positions[k]) for k, hits in counts.items()),
            "window_hits": before, "page_hits": after, "removed": before - after,
            "reduction_pct": round(100 * (before - after) / before, 2) if before else None,
            "references": sum(map(len, refs.values())),
            "link_terms_verified": True,
        },
        "变压器": example,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
