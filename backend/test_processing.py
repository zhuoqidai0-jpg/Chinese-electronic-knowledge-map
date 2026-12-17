import unittest
import tempfile
from pathlib import Path
from app import data_processing as dp
from app.pronunciation import fill, reading


def source(key, text="三相电源的定义"):
    return dict(id=key, book="教材", page=10, text=text, active=True)


def output(batch, quote="三相电源"):
    return {p["id"]:[dict(kind="译名",subject="三相电源",predicate="",value="three-phase source",
                          condition="",quote=quote)] for p in batch["passages"]}


class Pipeline(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "queue.db"

    def test_resume_incremental_review(self):
        records = [source("a"), source("b"), source("c","试求三相电源电压")]
        with dp.queue(self.path) as db:
            dp.sync(db, records)
            batch = dp.claim(db)
            self.assertEqual(len(batch["passages"]), 1)
            self.assertEqual(dp.status(db)["duplicates"],1)
            self.assertEqual(dp.status(db)["exercises"],1)
        with dp.queue(self.path) as db:
            self.assertFalse(dp.claim(db)["passages"])
            dp.finish(db,batch["token"],output(batch))
            dp.sync(db,records)
            item = dp.review(db)["items"][0]
            self.assertEqual(len(item["sources"]),2)
            dp.decide(db,item["id"],"rejected","译名待改")
            with self.assertRaises(ValueError):
                dp.decide(db,item["id"],"approved","冲突")
            self.assertFalse(dp.claim(db)["passages"])
            dp.sync(db,[source("a","三相电源的另一个定义")])
            self.assertFalse(dp.review(db,"rejected")["items"])
            batch = dp.claim(db)
            dp.finish(db,batch["token"],output(batch))
            self.assertEqual(dp.status(db)["items"],{"rejected":1})
            self.assertEqual(dp.status(db)["percent"],100)

    def test_lease_and_invalid_evidence(self):
        with dp.queue(self.path) as db:
            dp.sync(db,[source("x")])
            stale = dp.claim(db)
            db.execute("update jobs set expires=0")
            current = dp.claim(db)
            with self.assertRaises(ValueError):
                dp.finish(db,stale["token"],output(stale))
            for _ in range(2):
                dp.finish(db,current["token"],output(current,"伪造的三相电源"))
                current = dp.claim(db)
            self.assertEqual(dp.status(db)["jobs"],{"failed":1})
            self.assertFalse(dp.review(db)["items"])

    def test_machine_review_does_not_approve(self):
        with dp.queue(self.path) as db:
            dp.sync(db,[source("x")])
            batch=dp.claim(db)
            dp.finish(db,batch["token"],output(batch))
            key=dp.review(db)["items"][0]["id"]
            row=dict(item=key,verdict="待定",statement="确认译名",basis="原图",
                     source="x",evidence_hash=dp.evidence_hash(db,key))
            dp.import_reviews(db,[row])
            self.assertEqual(dp.status(db)["items"],{"unclear":1})
            self.assertEqual(dp.review(db,"unclear")["items"][0]["machine"]["basis"],"原图")
            dp.sync(db,[source("x"),source("y")])
            self.assertEqual(dp.status(db)["items"],{"pending":1})
            with self.assertRaises(ValueError):
                dp.import_reviews(db,[row])
            row.update(evidence_hash=dp.evidence_hash(db,key),verdict="校正")
            dp.import_reviews(db,[row])
            dp.decide(db,key,"rejected","修订")
            self.assertEqual(dp.status(db)["items"],{"rejected":1})
            with self.assertRaises(ValueError):
                dp.import_reviews(db,[row])

    def test_pinyin(self):
        self.assertEqual(reading("三相负载"),"sān xiàng fù zài")
        self.assertEqual(reading("相电压"),"xiàng diàn yā")
        self.assertEqual(reading("RC"),"RC")
        self.assertFalse(fill(dict(name="三相",pinyin="已核验")))


if __name__ == "__main__":
    unittest.main()
