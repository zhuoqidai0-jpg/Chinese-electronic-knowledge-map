import sqlite3
import unittest

from app.publication import active_records, digest, dump, publish, select, withdraw, fingerprint


class Publication(unittest.TestCase):
    def test_publish_repeat_and_withdraw(self):
        db = sqlite3.connect(":memory:")
        run = db.execute
        run("create table records(kind,id,body,primary key(kind,id))")
        src = dict(book="b", page=2, text="正文", active=True)
        rows = [dict(id="i", ref="s", job=fingerprint(src), book="b", page=2, review="校正")]
        batch = digest(dump(rows))
        with self.assertRaises(ValueError):
            publish(run, rows, "changed")
        publish(run, rows, batch)
        publish(run, rows, batch)
        self.assertEqual(len(list(active_records(run, {"s": src}))), 1)
        for update in [dict(active=False), dict(text="新文"), dict(exercise=True), dict(page=3)]:
            self.assertFalse(list(active_records(run, {"s": src | update})))
        withdraw(run, batch)
        self.assertFalse(list(active_records(run, {"s": src})))
        db.close()

    def test_relevance(self):
        item = dict(text="变压器的连接方法")
        self.assertEqual(select([item, item], "变压器", ["变压器"]), [item])
        self.assertFalse(select([item], "变压器的工作原理是什么", ["变压器"]))
