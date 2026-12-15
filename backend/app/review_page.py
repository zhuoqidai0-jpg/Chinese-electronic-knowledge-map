"""Apply reviewer decisions without modifying the original extraction responses."""

from html import escape as h
from .review import ROOT, FIGURES, NOTES, A, B, BOOKS, DEVICES
from .corpus import json, dump

decisions = [
    "对称三相正弦量的相位依次相差 120°。图示绕组的空间夹角也为 120°，两者分别说明。",
    "第 125 页基本要求中的误识别已改为“相电流”。",
    "U、V、W 三相绕组分别为 U1U2、V1V2、W1W2。1 为始端，2 为末端。",
    "A5 定义已认可。原句直接支持组成关系，输电功能为审核认可的说明。",
    "旋转因子、相量和电压求和采用第 126–127 页原图与注解。",
    "第 154 页的练习仅作附加项。题中参数不计入知识结论。",
    "第 16 页“品闸管”已校正为“晶闸管”。",
    NOTES["curve"],
    "额定电流、门槛电压及反向电压采用第 17–18 页原图与注解。",
    NOTES["recovery"],
    "第 18 页原图确认为 125～175 ℃，对应最高工作结温的教材取值范围。",
    "第 19 页“大功率单晶硅材料”和“半导体材料”保留。",
    "已按器件结构分开记录。普通单向晶闸管、典型 PNPN 型 GTO 采用四层三结描述。TRIAC 和 DIAC 仅列关联，见图 1-7 上方的审核补充。",
]
corrections = {
    "A2": "三个频率相同、有效值相等且相位互差 120° 的正弦电压或电流，按星形或三角形连接，构成对称三相正弦电源。",
    "B1": "多数普通电力二极管可按单个 PN 结理解，肖特基二极管的势垒结构需单列。",
    "B2": "教材描述普通整流二极管的反向恢复时间通常在 5 μs 以上。",
    "B3": "教材以恢复时间通常在 5 μs 以下描述快恢复二极管，超快速恢复型为 100 ns 以下。",
    "B4": "金属与半导体接触形成势垒，不能直接套用普通 PN 结模型。",
    "B5": "本页描述普通单向晶闸管，采用大功率单晶硅材料，四层半导体形成三个 PN 结。",
    "B9": "三个 PN 结的结论限定于本页所示结构。",
}


def run():
    old = ROOT / "review.html"
    if old.exists() and not (ROOT / "review-original.html").exists():
        (ROOT / "review-original.html").write_bytes(old.read_bytes())
    html = [
        """<!doctype html><html lang="zh"><meta charset=utf-8><meta name="viewport" content="width=device-width,initial-scale=1"><title>电语智图 · 审核记录</title>
<style>body{margin:32px auto;max-width:940px;padding:0 18px;font:16px/1.7 system-ui;color:#183154;background:#f4f7fb}article,figure,section{background:white;border:1px solid #d5e0ea;border-radius:12px;margin:14px 0;padding:20px}figure img{width:100%}a,summary{color:#135797;cursor:pointer}nav a{display:inline-block;margin:4px 16px 4px 0}small{color:#576f86}aside{white-space:pre-line;padding:12px;border-left:4px solid #c08030;background:#fff8ec}p{margin:9px 0}h2{margin-top:36px}strong{color:#04685d}blockquote{margin:8px 0;white-space:pre-wrap}</style>
<main><small>电语智图　/　GPT-6.3 Astra　/　两批抽样</small><h1>教材审核记录</h1>
<p>批注按字段处理。定义、译名和关系各自保留审核状态。点击原图查看大图。</p>
<nav><a href="#phase">三相电路</a><a href="#electronics">电力电子技术</a><a href="#records">13 条批注</a><a href="review-original.html">初稿</a></nav>"""
    ]
    for batch, letter, title in [
        ("phase", "A", "三相电路"),
        ("electronics", "B", "电力电子技术"),
    ]:
        html.append(f'<h2 id="{batch}">{letter}　{title}</h2>')
        for slug, p, _, _, caption, note, _ in FIGURES:
            if (p >= 125) != (letter == "A"):
                continue
            html.append(
                f'<figure id="{slug}"><small>{h(BOOKS[A if p>=125 else B])} · PDF {p}</small><h3>{h(caption)}</h3><a href="figures/{slug}.jpg"><img src="figures/{slug}.jpg" alt="{h(caption)}"></a><figcaption>{h(note)}</figcaption>'
            )
            if slug in NOTES:
                html.append("<aside>" + h(NOTES[slug]) + "</aside>")
            html.append("</figure>")
        if letter == "A":
            html.append(
                "<section><b>附加习题 · 第 154 页</b><p>练习要求计算有功功率、无功功率和视在功率。仅作练习，不从题干提取通用参数。</p></section>"
            )
        data = json.loads((ROOT / (batch + ".json")).read_text("utf8"))
        for i, r in enumerate(data["terms"] + data["edges"], 1):
            k = letter + str(i)
            label = (
                r["zh"] + " / " + r["en"]
                if "zh" in r
                else " → ".join(r[x] for x in ("subject", "relation", "object"))
            )
            status = (
                "定义已认可"
                if k == "A5"
                else ("已按批注限定范围" if k in corrections else "候选 · 未单独核验")
            )
            html.append(
                f'<article id="{k}"><small>PDF {r["page"]} · {status}</small><h3>{k}　{h(label)}</h3><p>{h(r.get("definition",r.get("condition","")))}</p>'
            )
            if k in corrections:
                html.append("<strong>" + h(corrections[k]) + "</strong>")
            html.append(
                "<details><summary>初始 OCR 引文 · 仅供对照</summary><blockquote>"
                + h(r["quote"])
                + "</blockquote></details></article>"
            )
    html.append('<h2 id="records">批注处理记录</h2><section>')
    for i, n in enumerate(decisions, 1):
        html.append(f"<p><strong>{i:02d}</strong>　{h(n)}</p>")
    html.append("</section></main></html>")
    (ROOT / "devices.json").write_text(dump(DEVICES), encoding="utf8")
    old.write_text("".join(html), encoding="utf8")
    (ROOT / "decisions.json").write_text(
        dump(dict(enumerate(decisions, 1))), encoding="utf8"
    )


if __name__ == "__main__":
    run()
