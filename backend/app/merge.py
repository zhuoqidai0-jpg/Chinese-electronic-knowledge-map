"""Validate AI suggestions against original OCR. Import once, never overwrite edits."""

from collections import Counter
from .corpus import DATA, uid, rows, dump, json, category, add, connect
from .extract import batches

REL = set(
    "下位于 包含部件 依据原理 具有功能 应用于 具有参数 表征量 可能出现 影响 产生 取决于 正比于 反比于 连接 转化为 单位为".split()
)


def prepare():
    nodes = {}
    edges = {}
    errors = []
    totals = Counter()

    def node(name, s):
        n = nodes.setdefault(
            uid(name),
            dict(
                id=uid(name),
                name=name,
                kind=category(name),
                en="",
                pinyin="",
                aliases="",
                frequency=0,
                entries=[],
                fields={},
                refs=[],
                core=False,
                verified=False,
                active=True,
            ),
        )
        if s["id"] not in n["refs"]:
            n["refs"].append(s["id"])
        return n

    from .relations import jobs

    for f, _, g in [*batches(), *jobs()]:
        if not f.exists():
            errors.append([f.name, "missing"])
            continue
        result = json.loads(f.read_text("utf8"))
        model = result["model"]
        for k in ("prompt_tokens", "completion_tokens"):
            totals[model + " " + k] += result["usage"][k]
        for kind in ["nodes", "edges"]:
            for row in result["data"].get(kind, []):
                try:
                    if not isinstance(row, list) or not all(
                        isinstance(x, str) for x in row[:-1]
                    ):
                        raise ValueError
                    if f.parent.name == "edges-v1":
                        quote = row[-1]
                        if not quote or not isinstance(quote, str):
                            raise ValueError
                        s = next(
                            (x for x in g if quote in x["text"].replace("\n", "")), None
                        )
                        if not s or not all(v in quote for v in (row[0], row[2])):
                            raise ValueError
                    else:
                        idx = int(row[-1])
                        if not 0 <= idx < len(g):
                            raise ValueError
                        s = g[idx]
                    text = s["text"].replace("\n", "")
                    if kind == "nodes":
                        a, en, pinyin, k, definition, _ = row
                        if (
                            not 2 <= len(a) <= 24
                            or a not in text
                            or not en
                            or not definition
                        ):
                            raise ValueError
                        n = node(a, s)
                        if not n["fields"]:
                            n.update(
                                kind=k,
                                en=en,
                                pinyin=pinyin,
                                fields={"专业概念": definition},
                                definition_ref=s["id"],
                                model=model,
                            )
                    else:
                        a, r, b, condition, _ = row
                        if (
                            r not in REL
                            or a == b
                            or not all(2 <= len(x) <= 24 and x in text for x in [a, b])
                        ):
                            raise ValueError
                        key = uid(dump([a, r, b, condition]))
                        e = edges.setdefault(
                            key,
                            dict(
                                id=key,
                                a=node(a, s)["id"],
                                b=node(b, s)["id"],
                                rel=r,
                                condition=condition,
                                refs=[],
                                active=True,
                                verified=False,
                                model=model,
                            ),
                        )
                        if s["id"] not in e["refs"]:
                            e["refs"].append(s["id"])
                except (TypeError, ValueError, IndexError, KeyError):
                    errors.append([f.name, row])
    with connect() as run:
        full = "\n".join(s["text"].replace("\n", "") for s in rows(run, "source"))
    for n in nodes.values():
        n["frequency"] = full.count(n["name"])
        n["core"] = bool(n["fields"] and n["frequency"] >= 2)
    # Known review findings for the supplied volume
    if uid("变压器") in nodes:
        n = nodes[uid("变压器")]
        n.update(kind="设备", pinyin="biàn yā qì", fields={})
        n.pop("definition_ref", None)
    for k, e in list(edges.items()):
        if e["a"] == uid("变压器") and e["b"] in (uid("软磁材料"), uid("感性无功功率")):
            errors.append(["review", edges.pop(k)])
    print(totals, len(nodes), len(edges), len(errors))
    (DATA / "verified-input.json").write_text(
        dump([nodes, edges, totals]), encoding="utf8"
    )
    (DATA / "exceptions.json").write_text(dump(errors), encoding="utf8")


def load():
    nodes, edges, totals = json.loads((DATA / "verified-input.json").read_text("utf8"))
    with connect() as run:
        existing = {n["id"]: n for n in rows(run, "node")}
        sources = {s["id"]: s for s in rows(run, "source") if s["active"]}
        for key, n in nodes.items():
            old = existing.get(key)
            if old and (old.get("version") or old.get("model")):
                continue
            if not all(
                i in sources and n["name"] in sources[i]["text"].replace("\n", "")
                for i in n["refs"]
            ):
                raise ValueError(key)
            if old:
                n.update(
                    entries=old["entries"],
                    aliases=old["aliases"],
                    pinyin=old["pinyin"] or n["pinyin"],
                    en=old["en"] or n["en"],
                    core=old["core"] or n["core"],
                    refs=list(dict.fromkeys(n["refs"] + old["refs"])),
                )
                run(
                    "update records set body=? where kind='node' and id=?",
                    (dump(n), key),
                )
            else:
                add(run, "node", n)
        known = {(e["a"], e["rel"], e["b"], e["condition"]) for e in rows(run, "edge")}
        for e in edges.values():
            if (e["a"], e["rel"], e["b"], e["condition"]) not in known:
                add(run, "edge", e)
        # Lexical records have their own identity and provenance. Do not infer
        # senses for homographs merely from their dictionary spelling.
        for n in rows(run, "node"):
            if (
                not n.get("definition_ref")
                or not n["pinyin"]
                or not n["en"]
                or len(n["entries"]) > 1
            ):
                continue
            ref = n["definition_ref"]
            if ref not in sources or n["name"] not in sources[ref]["text"].replace(
                "\n", ""
            ):
                continue
            word_id = uid("lexeme:" + n["name"] + ":" + n["pinyin"])
            word = dict(
                id=word_id,
                name=n["name"],
                en=n["en"],
                pinyin=n["pinyin"],
                aliases=n["aliases"],
                entries=n["entries"],
                kind="术语",
                core=False,
                frequency=n["frequency"],
                active=True,
                verified=False,
                fields={"汉语知识": n["pinyin"], "英语对应": n["en"]},
                refs=[ref],
                lexical=True,
            )
            add(run, "node", word)
            add(
                run,
                "edge",
                dict(
                    id=uid(word_id + "指称" + n["id"]),
                    a=word_id,
                    b=n["id"],
                    rel="指称",
                    condition="",
                    refs=[ref],
                    active=True,
                    verified=False,
                ),
            )
        add(run, "usage", dict(id=uid(dump(totals)), tokens=totals))
    print(totals)


if __name__ == "__main__":
    import sys

    if "load" in sys.argv:
        load()
    else:
        prepare()
