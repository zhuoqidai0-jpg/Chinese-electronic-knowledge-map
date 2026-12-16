"""Power Electronics, 2nd ed. Page-scoped transcriptions and reviewer notes."""
BOOK = "2b95c6510fa6d916"

PLATES = [
    ("scr-curve", 20, 664, 1028, "图 1-9　晶闸管阳极伏安特性曲线",
     "阳极伏安特性描述阳极与阴极间电压 U_A 和阳极电流 I_A 的关系。第一象限为正向特性，第三象限为反向特性。图中 I_H 为维持电流，U_BO 为正向转折电压，U_RO 为反向击穿电压。",
     "晶闸管|阳极伏安|正向特性|正向转折|正向阻断|维持电流|U_BO|U_RO|SCR"),
    ("scr-model", 20, 154, 653, "图 1-8　晶闸管双晶体管模型与工作原理",
     "双晶体管模型中，VT₁ 为 P₁N₁P₂（PNP），VT₂ 为 N₁P₂N₂（NPN）。门极电流 I_G 流入 NPN 管的基极，成为 I_B2。NPN 管的集电极电流 I_C2 流入 PNP 管的基极，PNP 管的集电极电流 I_C1 又流入 NPN 管的基极，形成增强式正反馈。稳定导通后，即便 I_G = 0，I_C1 仍流入 NPN 管基极。",
     "晶闸管工作原理|晶闸管的工作原理|双晶体管|正反馈|门极电流|I_C1|I_B2"),
    ("scr-heat", 20, 75, 155, "晶闸管的管耗与冷却",
     "管耗产生热量，使管芯温度升高。超过允许值会损坏器件，因此需要散热和冷却。教材列出自然冷却（散热片）、风冷（风扇）和水冷。",
     "管耗|晶闸管散热|自然冷却|风冷|晶闸管冷却"),
    ("scr-turn", 21, 78, 364, "晶闸管的正向转折与反向特性",
     "当 I_G = 0，U_A 增至 U_BO 时，漏电流急剧增大，晶闸管导通，正向压降降低。多次硬开通会损坏器件。门极触发电流越大，正向转折电压越低。反向电压超过 U_RO 时可能发生反向击穿。",
     "晶闸管伏安|晶闸管的伏安|阳极伏安|正向转折|正向特性|反向特性|硬开通|U_RO|U_BO"),
    ("scr-test", 21, 365, 908, "图 1-10　晶闸管导通试验电路",
     "阳极 A 和阴极 K 接主电路，门极 G 和阴极 K 接控制晶闸管的控制电路。关断条件是流过晶闸管阳极的电流小于维持电流。",
     "晶闸管关断|晶闸管的关断|关断条件|导通条件|导通试验|控制晶闸管|灯亮|维持电流"),
]
ANCHORS = dict(zip((p[0] for p in PLATES),
                   (BOOK + "-" + s for s in ["20-280","20-0","20-0","21-0","21-280"])))
HEAT = "晶闸管管耗是工作过程中消耗并转化为热量的总功率，影响发热量、结温升高和散热器规格的选择。"
NATURAL = "自然冷却（自冷）不依赖风扇或水泵，靠散热器与周围空气的自然对流和热辐射带走热量。"
FAN = "风冷通过风扇强制空气对流，配合铝或铜制散热器带走导通与开关损耗产生的热量，以控制结温。"
TRANSISTOR = "晶体管通常是由半导体材料制成的三端器件，用于信号放大和电子开关，是芯片与电子电路的基础元件。"
FORWARD = ("普通晶闸管的正向特性分两种情况。I_G = 0 时，U_A 未达到 U_BO，器件处于高阻的正向阻断状态，只有很小的漏电流。达到转折点后电流迅速增加，应避免依靠过压转折导通。"
           "施加足够的正向门极触发电流可使器件提前导通。通态压降可在约 1 V 量级，实际值随器件和工况变化，电流受电源和外电路限制。"
           "稳定导通后，即使撤去门极电流，只要阳极电流 I_A 大于维持电流 I_H，仍可保持导通。")
LAMP = "图 1-10(c) 及本页第③条记载，晶闸管承受反向电压、S 断开时灯亮。此处仅记录该图示例，不作为普通晶闸管反向导通的一般结论。"
NOTES = {"scr-heat": HEAT + NATURAL + FAN, "scr-model": TRANSISTOR,
         "scr-curve": FORWARD, "scr-test": LAMP}
NOTES = {k:"审核补充 · " + v for k,v in NOTES.items()}
CURVE, MODEL, COOLING, TURN, TEST = [p[5] for p in PLATES]


def corrected(s):
    key = s["id"]
    if not key.startswith(BOOK + "-"):
        return s
    entries = {
        "20-0": (COOLING + MODEL, ["scr-heat","scr-model"]),
        "20-280": ("PNP 管的集电极电流 I_C1 又流入 NPN 管的基极，如此循环，产生强烈的增强式正反馈过程。两个晶体管很快饱和导通。晶闸管稳定导通后，即使 I_G = 0，I_C1 仍流入 NPN 管基极，晶闸管继续保持导通。阳极电流小于维持电流，晶闸管才可恢复阻断状态。" + CURVE, ["scr-model","scr-curve"]),
        "20-560": (CURVE + "正向特性见第一象限。当 I_G = 0 时，若 U_A 尚未达到正向转折电压 U_BO，晶闸管处于正向阻断状态（续见第 21 页）。", ["scr-curve"]),
        "21-0": (TURN, ["scr-turn"]),
        "21-280": (TEST + "导通条件为阳极加正向电压，门极加适当正向电压。" + LAMP, ["scr-test"]),
    }
    suffix = key[len(BOOK)+1:]
    if suffix == "21-560" and "（四）" in s["text"]:
        return {**s, "text": TEST + "稳定导通后，撤去触发电压仍可维持导通。\n（四）" + s["text"].split("（四）",1)[1].replace("品闸管","晶闸管"),
                "presentation":"校对注解及后续 OCR", "figure_keys":["scr-test"]}
    if suffix not in entries:
        return s
    text, keys = entries[suffix]
    return {**s, "text":text, "presentation":"教材原图注解", "figure_keys":keys}
