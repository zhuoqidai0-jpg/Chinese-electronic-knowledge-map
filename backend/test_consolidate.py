import sqlite3
import unittest
from contextlib import contextmanager
from unittest.mock import patch
from app import main, corpus
from app.library import link_terms


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.run = db.execute
        self.run("create table records(kind,id,body,primary key(kind,id))")

        @contextmanager
        def connect():
            with db:
                yield db.execute
        mock = patch.object(main, "connect", connect)
        mock.start()
        self.addCleanup(mock.stop)
        for key in "abc":
            corpus.add(self.run, "node", dict(id=key, name=key*2, en="", aliases="",
                       active=True, refs=[key], entries=[{"id":key}], frequency=0))
            corpus.add(self.run, "source", dict(id=key, text="aa bb", active=True,
                       book="A" if key!="c" else "B", library=True, page=1, offset=0))
        self.edge = dict(a="a", b="c", rel="包含", condition="", active=True, refs=["a"])

    def get(self, key, kind="edge"):
        return corpus.fetch(self.run, kind, key)

    def test_exact_scope_replay_and_outage(self):
        from app import data_processing as dp
        from app.campaign import dispatch
        with dp.queue(":memory:") as db:
            dp.sync(db, [dict(book=b,page=10,text="变压器是设备",active=True,id=b)
                         for b in ["A.pdf","B.pdf"]])
            lease = dispatch(db,"claim",dict(book="A.pdf"))
            self.assertTrue(dispatch(db,"claim",dict(book="B.pdf"))["busy"])
            dispatch(db,"finish",dict(token=lease["token"],error="outage"))
            lease = dispatch(db,"claim",dict(book="A.pdf"))
            p=lease["passages"][0]
            item=dict(kind="定义",subject="变压器",value="设备",quote="变压器是设备",
                      predicate="",condition="")
            payload=dict(token=lease["token"],results={p["id"]:[item]})
            first=dispatch(db,"finish",payload)
            self.assertEqual(first,dispatch(db,"finish",payload))
            self.assertEqual(len(dp.review(db)["items"][0]["sources"]),2)
            self.assertFalse(dispatch(db,"claim",dict(book="B.pdf"))["passages"])

    def test_merge(self):
        for key, fields in [
            ("keep",dict(a="b",refs=["b"])), ("dup",{}), ("dup2",dict(refs=["c"])),
            ("condition", dict(condition="开路")), ("back", dict(a="c",b="a")),
            ("term",dict(a="c",b="a",rel="指称")), ("loop",dict(b="b"))]:
            corpus.add(self.run, "edge", self.edge | fields | dict(id=key))
        req=main.Merge(source="a", target="b", reason="test")
        preview=main.merge(req)
        self.assertTrue(self.get("dup")["active"])
        req.preview=False
        self.assertEqual(preview, main.merge(req))
        self.assertEqual(self.get("keep")["refs"],["b","a","c"])
        self.assertEqual(self.get("dup2")["merged_into"],"keep")
        self.assertEqual(self.get("term")["b"],"b")
        self.assertEqual(self.get("back")["b"],"b")
        self.assertTrue(self.get("condition")["active"])
        self.assertFalse(self.get("loop")["active"])
        self.assertEqual(self.get("b","node")["collapsed_refs"],["a"])
        self.assertEqual(self.get("b","node")["refs"],["b","a"])
        self.assertEqual(len(corpus.rows(self.run,"audit")),preview["changed"])

    def test_import(self):
        records=[self.edge | dict(id=k,refs=[k]) for k in "abc"]
        req=main.Change(kind="edge",records=records,reason="test")
        self.assertEqual(main.change(req)["changed"],3)
        self.assertEqual(corpus.rows(self.run,"edge"),[])
        req.preview=False
        main.change(req)
        self.assertEqual(self.get("a")["refs"],list("abc"))
        self.assertEqual(len(corpus.rows(self.run,"edge")),1)
        self.assertEqual(main.change(req)["changed"], 0)
        self.assertEqual(self.get("a")["refs"],list("abc"))

    def test_all_passages(self):
        link_terms(self.run)
        before=self.get("a","node")
        self.assertEqual(set(before["refs"]),set("abc"))
        self.assertEqual(before["library_book_count"],2)
        self.assertEqual(before["frequency"],2)
        link_terms(self.run)
        self.assertEqual(self.get("a","node"),before)
