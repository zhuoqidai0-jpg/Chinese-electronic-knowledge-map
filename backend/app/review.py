"""Page-specific errata and figure annotations. Original OCR remains immutable."""

import re
from . import scr_review
from .corpus import DATA, uid

A = "3d26e6a3cf"
B = "2b95c6510fa6d916"
BOOKS = {A: "电路与磁路(第三版).pdf", B: "电力电子技术.pdf"}
ROOT = DATA.parent / "astra"
# Bounds in the PDF's displayed coordinate system scaled to 810 units across.
FIGURES = [
    (
        "windings",
        125,
        735,
        1076,
        "三相绕组与端子",
        "U、V、W 是三相。U1、V1、W1 为绕组始端，U2、V2、W2 为末端。图示三个绕组在空间上相隔 120°。",
        "三相电路|三相电源|三相发电机|三相交流发电机|三相绕组|U1U2|相电流",
    ),
    (
        "phasors",
        126,
        86,
        640,
        "式（4-1）、（4-2）与图 4-2",
        "对称三相正弦电压同频、有效值相等，相位依次相差 120°。以 U 相为参考，三相相角依次为 0°、−120°、+120°。",
        "三相电路|三相电源|三相电压|三相正弦|相位差|相量|120°",
    ),
    (
        "rotation",
        126,
        646,
        978,
        "旋转因子与式（4-3）",
        "a 表示逆时针旋转 120°，a² 等效于旋转 −120°。以 U 相为参考，V、W 两相的相量分别由 U 相相量乘以 a² 和 a 得到。",
        "旋转因子|三相电路|三相电压|相量|三相正弦",
    ),
    (
        "sum",
        127,
        88,
        275,
        "式（4-4）、（4-5）",
        "由 1 + a² + a = 0 可知，对称三相正弦电压的相量和为零，任一时刻的瞬时值之和也为零。适用条件是三相对称。",
        "旋转因子|三相电路|三相电压|三相正弦|电压求和|相量",
    ),
    (
        "curve",
        17,
        404,
        733,
        "图 1-4　伏安特性",
        "U_FO 为门槛电压，U_RSM 为反向不重复峰值电压，U_ROM 为图中反向击穿电压。下方的 I_F 是正向平均电流。",
        "肖特基|电力二极管|门槛电压|反向电压|伏安特性|反向击穿",
    ),
    (
        "current",
        17,
        603,
        855,
        "式（1-1）　额定电流",
        "I_F 表示正向平均电流，I_DM 是流过二极管的最大有效电流。式中 1.57 对应正弦半波的有效值与平均值之比。教材给出的裕量为 1.5～2 倍，适用条件见原图。",
        "电力二极管|二极管额定电流|正向平均电流|额定电流公式",
    ),
    (
        "reverse",
        17,
        955,
        1096,
        "反向电压符号",
        "U_RRM 是反向重复峰值电压，U_RSM 是反向不重复峰值电压，U_DM 为电路中承受的最大峰值电压。式（1-2）续见第 18 页。",
        "电力二极管|反向电压|反向重复峰值电压|反向不重复峰值电压",
    ),
    (
        "rating",
        18,
        82,
        199,
        "式（1-2）与最高工作结温",
        "教材以 U_DM 的 2～3 倍说明 U_RRM 的选取。最高工作结温 T_JM 的教材取值范围为 125～175 ℃，具体型号应查数据表。",
        "电力二极管|反向电压|反向重复峰值电压|结温",
    ),
    (
        "recovery",
        18,
        205,
        555,
        "二极管类型与恢复时间",
        "本书按 5 μs 区分普通和快恢复二极管，超快速恢复型写作 100 ns 以下。肖特基二极管利用金属与半导体接触形成的势垒。",
        "恢复时间|普通二极管|整流二极管|快恢复|肖特基|FRD|t_rr|电力二极管",
    ),
    (
        "scr",
        19,
        99,
        299,
        "晶闸管的材料与结构",
        "第 19 页所述普通单向晶闸管采用大功率单晶硅材料，具有四层半导体和三个 PN 结，引出阳极 A、阴极 K、门极 G。",
        "晶闸管|品闸管|四层三结|SCR|DIAC|TRIAC|GTO|双向触发二极管",
    ),
    (
        "junctions",
        19,
        697,
        935,
        "图 1-7　内部结构及等效电路",
        "图示 P₁、N₁、P₂、N₂ 四层及 J₁、J₂、J₃ 三个结，适用于本节图示器件。",
        "晶闸管|四层三结|SCR|DIAC|TRIAC|GTO|双向触发二极管",
    ),
]
DEVICES = {
    "SCR": "普通单向晶闸管。PNPN 四层三结，端子为阳极、阴极和门极。教材第 19 页图 1-7 支持本条。",
    "GTO": "可关断晶闸管。典型 PNPN 型为四层三结，可由门极控制关断。",
    "TRIAC": "双向晶闸管。两个方向均可导通，不将整个器件标为单个四层三结。",
    "DIAC": "双向触发二极管。可有三层或五层结构，不归入四层三结。",
}
NOTES = {
    "scr": "审核补充 · 关联器件（不属于第 19 页引文）\n"
    + "\n".join(f"{k}　{v}" for k, v in DEVICES.items() if k != "SCR"),
    "recovery": "审核补充 · 常见普通整流二极管的反向恢复时间 t_rr 多为微秒量级，部分为几百纳秒到几微秒。FRD 常见几十至几百纳秒，部分超快型号可达约 25 ns 或更短。器件和测试条件会影响数值，以上不是统一分界。",
    "curve": "审核补充 · 多数普通电力二极管可用单个 PN 结近似描述。肖特基二极管需单独说明金属与半导体势垒。",
}


FIGURES.extend(scr_review.PLATES)
NOTES.update(scr_review.NOTES)


def figures(q):
    items = [
        dict(
            slug=k,
            page=p,
            title=t,
            note=n,
            extra=NOTES.get(k, ""),
            book=BOOKS[A if p >= 125 else B],
            url=f"/api/figures/{k}.jpg",
        )
        for k, p, _, _, t, n, terms in FIGURES
        if any(s.lower() in q.lower() for s in terms.split("|"))
    ]

    if re.search("晶闸管|阳极伏安|SCR|U_BO|U_RO",q,re.I) and "二极管" not in q:
        items = [item for item in items if item["page"] >= 19]
    priorities = [
        ("管耗|自然冷却|风冷","scr-heat"),
        ("关断条件|导通试验|灯亮","scr-test"),
        ("双晶体管|正反馈|晶闸管的?工作原理","scr-model"),
        ("阳极伏安|晶闸管.*伏安|正向特性|正向转折|U_BO|U_RO","scr-curve"),
        ("额定电流|正向平均电流", "current"),
        ("恢复时间|快恢复|肖特基", "recovery"),
        ("结温", "rating"),
        ("反向电压|反向重复", "reverse"),
        ("旋转因子", "rotation"),
        ("求和|电压之和", "sum"),
        ("相量|相位|120°", "phasors"),
        ("四层三结", "junctions"),
    ]
    first = next((k for pat, k in priorities if re.search(pat, q)), None)
    items.sort(key=lambda x: x["slug"] != first)
    return items


# Replace only the disputed clause in views. Other evidence on the same page stays available.
REVIEWED_CLAUSES = {
    B + "-110-280": ("读数相对较小", "控制极G。", "本页两处阻值判据矛盾，不能据此确定第一阳极和门极。"),
    B + "-110-840": ("再将旋钮拨至", "余下是T2极。", "本页两处阻值判据矛盾，不能据此确定第一阳极和门极。"),
    B + "-179-0": ("对于大功率电路", "短路限流电阻的目的。", "在所述大功率电路中，启动时由电阻限制浪涌电流。滤波器完成充电后，旁路开关导通，使电流绕过启动限流电阻。"),
    B + "-190-840": ("另外，在运行时", "使效率有所降低。", "有环流方式下，环流会造成额外损耗，降低运行效率。"),
}


def annotation(s):
    s = scr_review.corrected(s)
    k = s["id"]
    if not k.startswith((A + "-", B + "-")):
        return s
    text = s["text"]
    page = s["page"]
    if k in REVIEWED_CLAUSES:
        start, end, replacement = REVIEWED_CLAUSES[k]
        corrected, count = re.subn(re.escape(start) + ".*?" + re.escape(end),
                                   "【复核】" + replacement, text.replace("\n", ""), count=1)
        if count:
            return {**s, "text": corrected, "presentation": "教材语段（含审核校注）",
                    "conflict": page == 110}
    if k.startswith(A + "-") and page == 125:
        text = re.sub(r"相电\s*回\s*回\s*流", "相电流", text)
        text = re.sub(r"([UVW])I", r"\g<1>1", text).replace("120。", "120°")
    if k.startswith(B + "-") and page in [16, 19]:
        text = text.replace("品闸管", "晶闸管")
    if k.startswith(B + "-") and page == 18:
        text = (
            text.replace("125、175 ℃", "125～175 ℃")
            .replace("5以上", "5 μs 以上")
            .replace("5以下", "5 μs 以下")
        )
    keys = []
    if k.startswith(A + "-126-"):
        keys = ["phasors", "rotation"]
    elif k == A + "-127-0":
        keys = ["sum"]
    elif k.startswith(B + "-17-"):
        keys = ["curve", "current", "reverse"]
    elif k in [B + "-18-0", B + "-18-280"]:
        keys = ["rating", "recovery"] if k.endswith("-0") else ["recovery"]
    if keys:
        text = "\n".join(n for slug, _, _, _, t, n, _ in FIGURES if slug in keys)
    if text == s["text"]:
        return s
    return {
        **s,
        "text": text,
        "presentation": "教材原图注解" if keys else "已校对文字",
        "figure_keys": keys,
    }


def available_figures(query, sources):
    # Refer only to active records. Each clip is tied to its source page.
    anchors = {
        **scr_review.ANCHORS,
        "windings": A + "-125-20",
        "phasors": A + "-126-2",
        "rotation": A + "-126-12",
        "sum": A + "-127-0",
        "curve": B + "-17-280",
        "current": B + "-17-560",
        "reverse": B + "-17-560",
        "rating": B + "-18-0",
        "recovery": B + "-18-0",
        "scr": B + "-19-0",
        "junctions": B + "-19-280",
    }
    return [
        dict(item, ref=anchors[item["slug"]])
        for item in figures(query)
        if anchors[item["slug"]] in sources
        and (ROOT / "figures" / (item["slug"] + ".jpg")).is_file()
    ]


def publish_definition():
    from .main import Change, change
    from .corpus import connect, fetch

    key = uid("三相输电线路")
    with connect() as run:
        n = fetch(run, "node", key)
    if n is None or not n["active"]:
        raise ValueError("Missing concept")
    text = "三相电路中承担电能传输的线路。"
    if n["fields"].get("专业概念") not in (None, "", text):
        raise ValueError("已有定义，请人工合并")
    row = dict(
        id=key,
        version=n.get("version", 0),
        fields={**n["fields"], "专业概念": text},
        definition_ref=A + "-125-3",
        definition_review="A5 定义已获认可，功能描述为审核补充",
        refs=list(dict.fromkeys(n["refs"] + [A + "-125-3"])),
    )
    return change(
        Change(
            kind="node",
            records=[row],
            reason="批注 4 · A5 仅确认定义，保留译名审核状态",
            preview=False,
        )
    )["changed"]


def render(plates=FIGURES):
    import pypdfium2 as pdf

    (ROOT / "figures").mkdir(parents=True, exist_ok=True)
    for slug, num, top, bottom, *_ in plates:
        book = BOOKS[A if num >= 125 else B]
        doc = pdf.PdfDocument(DATA.parent / "book_pdf" / book)
        page = doc[num - 1]
        u = page.get_width() / 810
        bitmap = page.render(
            scale=2 / u, crop=(45 * u, page.get_height() - bottom * u, 45 * u, top * u)
        )
        bitmap.to_pil().save(ROOT / "figures" / (slug + ".jpg"), quality=94)
        bitmap.close()
        page.close()
        doc.close()


if __name__ == "__main__":
    render()
