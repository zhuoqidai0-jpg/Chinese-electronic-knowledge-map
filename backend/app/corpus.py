import csv
import hashlib
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.getenv("ELECTRO_DATA", ROOT.parent / "data" / "out"))
DB = DATA / "electro.db"


@contextmanager
def connect():
    if url := os.getenv("DATABASE_URL"):
        import psycopg

        db = psycopg.connect(url)
        execute = lambda sql, args=(): db.execute(sql.replace("?", "%s"), args)
    else:
        db = sqlite3.connect(DB, timeout=20)
        execute = db.execute
    try:
        yield execute
        db.commit()
    finally:
        db.close()


def dump(obj):
    return json.dumps(obj, ensure_ascii=False)


def uid(s):
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def fetch(run, kind, key):
    row = run("select body from records where kind=? and id=?", (kind, key)).fetchone()
    return json.loads(row[0]) if row else None


def rows(run, kind):
    return [
        json.loads(r[0])
        for r in run("select body from records where kind=? order by id", (kind,))
    ]


def add(run, kind, obj):
    run(
        "insert into records values(?,?,?) on conflict(kind,id) do nothing",
        (kind, obj["id"], dump(obj)),
    )


CHAPTERS = {
    7: "第一章 电路的基本概念和基本定律",
    36: "第二章 直流电阻电路的分析",
    74: "第三章 正弦交流电路",
    125: "第四章 三相正弦交流电路",
    156: "第五章 非正弦周期电流电路",
    173: "第六章 线性电路过渡过程的时域分析",
    200: "第七章 磁路与铁心线圈",
    227: "附录 A",
    229: "附录 B 磁场基本知识及电磁感应",
}
GLOSS = dict(
    item.split("=", 1)
    for item in """变压器=transformer
互感器=instrument transformer
电流互感器=current transformer
电压互感器=voltage transformer
电力变压器=power transformer
互感=mutual inductance
自感=self-inductance
电磁感应=electromagnetic induction
铁心=iron core
绕组=winding
额定电压=rated voltage
额定电流=rated current
额定功率=rated power
电流=electric current
电压=voltage
电路=circuit
磁路=magnetic circuit
电源=power source
负载=load
中间环节=intermediate link
三相电路=three-phase circuit
三相电源=three-phase source
三相负载=three-phase load
三相输电线路=three-phase transmission line
电阻=resistance
电容=capacitance
电感=inductance
电阻器=resistor
电容器=capacitor
电感器=inductor
电动机=electric motor
发电机=generator
电机=electric machine
电功率=electric power
功率因数=power factor
有功功率=active power
无功功率=reactive power
视在功率=apparent power
磁通=magnetic flux
磁感应强度=magnetic flux density
电动势=electromotive force
欧姆定律=Ohm's law
基尔霍夫定律=Kirchhoff's laws
线圈=coil
交流电路=AC circuit
直流电路=DC circuit
集总参数电路=lumped circuit
分布参数电路=distributed circuit
短路=short circuit
开路=open circuit
硅钢片=silicon steel sheet
软磁材料=soft magnetic material""".splitlines()
)


def category(name):
    for suffix, kind in [
        ("定律|感应|互感|自感", "原理"),
        ("绕组|铁心|线圈|叶片", "部件"),
        ("额定.*", "技术参数"),
        ("电压|电流|功率|磁通|电阻|电容|电感|电动势", "物理量"),
        ("机|器|电源", "设备"),
        ("短路|断路", "故障现象"),
        ("电路|磁路", "电路"),
        ("材料|钢片", "材料"),
    ]:
        if re.search("(" + suffix + ")$", name):
            return kind
    return "术语"


def chunks(pages, book):
    for p in pages:
        n = p["pdf_page"]
        if not 7 <= n <= 243:
            continue
        chapter = CHAPTERS[max(x for x in CHAPTERS if x <= n)]
        for i, m in enumerate(re.finditer(r"[^。！？]{1,360}[。！？]?", p["clean"])):
            text = m[0].strip()
            if len(text) < 6:
                continue
            yield dict(
                id=f"{book['sha256'][:10]}-{n}-{i}",
                book=book["source"],
                edition="第三版",
                chapter=chapter,
                page=n,
                text=text,
                offset=m.start(),
                active=True,
            )


# Each rule requires a verbatim cue on the source page.
RULES = [
    ("变压器", "依据原理", "互感", "变压器就是基于互感原理"),
    ("变压器", "包含部件", "铁心", "变压器铁心"),
    ("变压器", "具有参数", "额定电压", "变压器等一些电气设备器件都是按照额定电压"),
    (
        "变压器",
        "具有参数",
        "额定电流",
        "变压器等一些电气设备器件都是按照额定电压、额定电流",
    ),
    ("硅钢片", "下位于", "软磁材料", "软磁材料有硅钢片"),
    *[
        ("电路", "包含部件", x, "完整的电路主要由电源、负载和中间环节")
        for x in ("电源", "负载", "中间环节")
    ],
    *[
        ("三相电路", "包含部件", x, "三相电路由三相电源、三相负载和三相输电线路")
        for x in ("三相电源", "三相负载", "三相输电线路")
    ],
    *[
        (x, "下位于", "电路", "电路可分为集总参数电路和分布参数电路")
        for x in ("集总参数电路", "分布参数电路")
    ],
]


def build():
    book = json.loads((DATA / "book.json").read_text("utf8"))
    pages = [
        json.loads(l) for l in (DATA / "pages.jsonl").read_text("utf8").splitlines()
    ]
    sources = list(chunks(pages, book))
    words = {}
    with connect() as run:
        run(
            "create table if not exists records(kind text,id text,body text,primary key(kind,id))"
        )
        with (DATA / "terms.csv").open(encoding="utf-8-sig") as file:
            for r in csv.DictReader(file):
                add(run, "candidate", r)
                words.setdefault(r["term"], []).append(r)
        for s in sources:
            add(run, "source", s)
        texts = [s["text"].replace("\n", "") for s in sources]
        full = "\n".join(texts)
        for name in sorted(words.keys() | GLOSS.keys()):
            entries = words.get(name, [])
            count = full.count(name)
            refs = (
                [s["id"] for s, t in zip(sources, texts) if name in t] if count else []
            )
            add(
                run,
                "node",
                dict(
                    id=uid(name),
                    name=name,
                    en=GLOSS.get(name, ""),
                    aliases="铁芯" if name == "铁心" else "",
                    kind=category(name),
                    pinyin=entries[0]["pinyin"] if entries else "",
                    entries=entries,
                    frequency=count,
                    core=bool(count and name in GLOSS),
                    refs=refs,
                    active=True,
                    verified=False,
                    fields={},
                ),
            )
        for a, rel, b, cue in RULES:
            refs = [s["id"] for s, t in zip(sources, texts) if cue in t]
            if refs:
                add(
                    run,
                    "edge",
                    dict(
                        id=uid(a + rel + b),
                        a=uid(a),
                        b=uid(b),
                        rel=rel,
                        condition="",
                        refs=refs,
                        active=True,
                        verified=False,
                    ),
                )
        print({k: len(rows(run, k)) for k in ("node", "edge", "source", "candidate")})


if __name__ == "__main__":
    build()
