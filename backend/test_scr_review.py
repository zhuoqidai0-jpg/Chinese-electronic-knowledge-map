import unittest

from app.review import annotation, figures, B


class SCRReview(unittest.TestCase):
    def test_reviewed_clauses(self):
        row = dict(id=B+"-110-840", page=110, text="前文。再将旋钮拨至一处，余下是T2极。后文。")
        fixed = annotation(row)
        self.assertTrue(fixed["conflict"])
        self.assertNotIn("旋钮", fixed["text"])
        self.assertTrue(fixed["text"].endswith("后文。"))
        self.assertIn("旋钮", row["text"])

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
