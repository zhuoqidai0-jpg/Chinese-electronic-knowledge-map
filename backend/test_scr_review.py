import unittest

from app.review import annotation, figures, B


class SCRReview(unittest.TestCase):
    def test_device_specific_curve(self):
        for query in ("晶闸管的阳极伏安特性曲线", "阳极伏安特性"):
            names = [x["slug"] for x in figures(query)]
            self.assertEqual(names[0], "scr-curve")
            self.assertNotIn("curve", names)
        self.assertIn("curve", [x["slug"] for x in figures("电力二极管伏安特性")])

    def test_model_and_current(self):
        row = dict(id=B+"-20-0", page=20, text="原始 OCR")
        result = annotation(row)
        self.assertEqual(row["text"], "原始 OCR")
        for phrase in ["P₁N₁P₂", "N₁P₂N₂", "I_G = 0", "I_C1 仍流入"]:
            self.assertIn(phrase, result["text"])
        self.assertNotIn("I_C1 = 0", result["text"])
        self.assertNotIn("P₁N₁P₂", annotation({**row, "id":"other-20-0"})["text"])

    def test_lamp_and_turnoff(self):
        text = annotation(dict(id=B+"-21-280",page=21,text="OCR"))["text"]
        self.assertIn("图 1-10(c)",text)
        self.assertIn("小于维持电流",text)
        self.assertIn("仅记录该图示例",text)
