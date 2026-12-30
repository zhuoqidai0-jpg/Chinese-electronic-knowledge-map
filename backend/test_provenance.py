import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.corpus import add, fetch
from app.provenance import reconcile
from app.publication import fingerprint
from run_campaign import sync_experts


class SourceCatalog(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"DATABASE_URL": ""})
        env.start()
        self.addCleanup(env.stop)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.run_sql = db.execute
        db.execute("create table records (kind text,id text,body text,primary key(kind,id))")
        self.sha = hashlib.sha256(b"source").hexdigest()
        self.title = "教材.pdf"
        self.original = dict(id=self.sha[:16]+"-6-280", page=6, book=self.title,
                             chapter="章节待核", edition="版本待核", active=True, text="证据文本", offset=280)
        add(db.execute,"source",self.original)
        db.commit()
        self.span = dict(start=5,end=9,chapter="第一章",basis="第 5 页章首页",
                         printed_start=1,verified=True)
        self.book = dict(title="教材", book=self.title, sha256=self.sha, authors="作者", publisher="出版社",
                         year=2024, edition="第2版", isbn="123", pages=12, passages=1, ranges=[self.span])
        self.manifest = dict(books=[self.book])
        self.db = db

    def source(self):
        return fetch(self.run_sql, "source", self.original["id"])

    def test_preview_apply_replay_and_preserve_extraction(self):
        plan = reconcile(self.run_sql,self.manifest)
        self.assertEqual(self.source(), self.original)
        with self.db:
            reconcile(self.run_sql,self.manifest,plan["token"])
        current = self.source()
        self.assertEqual(current["printed_page"],2)
        self.assertEqual(current["chapter"],"第一章")
        self.assertEqual(current["edition"],"第2版")
        self.assertEqual(fingerprint(current),fingerprint(self.original))
        self.assertEqual(reconcile(self.run_sql,self.manifest)["changed"],0)
        self.assertEqual(self.run_sql("select count(*) from records where kind='audit'").fetchone()[0],1)

    def test_manifest_and_database_changes_invalidate_preview(self):
        token = reconcile(self.run_sql,self.manifest)["token"]
        self.span["chapter"]="另一章"
        with self.assertRaises(ValueError),self.db:
            reconcile(self.run_sql,self.manifest,token)
        self.assertEqual(self.source(),self.original)
        self.span["chapter"]="第一章"
        self.run_sql("update records set body=?", (json.dumps(dict(self.original,version=3)),))
        self.db.commit()
        with self.assertRaises(ValueError),self.db:
            reconcile(self.run_sql,self.manifest,token)

    def test_fail_closed_on_bad_identity_missing_page_and_overlap(self):
        for fields in [dict(sha256="1"*64),dict(ranges=[]),dict(ranges=[self.span]*2),
                       dict(passages=2),dict(source_file="../other.pdf")]:
            with self.assertRaises(ValueError):
                reconcile(self.run_sql, dict(books=[dict(self.book,**fields)]))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/self.title
            path.write_bytes(b"different")
            with self.assertRaises(ValueError):
                reconcile(self.run_sql,self.manifest,pdf_dir=Path(d))
            path.write_bytes(b"source")
            self.assertEqual(reconcile(self.run_sql,self.manifest,pdf_dir=Path(d))["changed"],1)

    def test_no_guessed_printed_page(self):
        with self.db:
            reconcile(self.run_sql,self.manifest,reconcile(self.run_sql,self.manifest)["token"])
        self.assertEqual(self.source()["printed_page"],2)
        del self.span["printed_start"]
        self.span["verified"]=False
        plan = reconcile(self.run_sql,self.manifest)
        self.assertEqual(plan["needs_review"],1)
        with self.db:
            reconcile(self.run_sql,self.manifest,plan["token"])
        self.assertNotIn("printed_page", self.source())


class ReferralSync(unittest.TestCase):
    def test_sync_is_opt_in_and_only_marks_received_pages(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{"ELECTRO_PDFS":tmp}):
            root=Path(tmp)
            (root/"screened").mkdir()
            row=dict(job="j",page=1, item=dict(subject="a",quote="a"),review=dict(status="专家复核"))
            ignore=copy.deepcopy(row)
            ignore["review"]["status"]="原图确认"
            (root/"screened"/"f.json").write_text(json.dumps(dict(book="b.pdf",entries=[ignore,row,row])))
            with patch("run_campaign.transfer") as tx,patch("run_campaign.expert_pages",return_value=[{}]):
                sync_experts(root)
                tx.assert_not_called()
                (root/"SYNC_EXPERT").touch()
                tx.side_effect=[None,OSError("offline")]
                with self.assertRaises(OSError):
                    sync_experts(root)
                self.assertFalse((root/"expert-sync.json").exists())
                tx.side_effect=None
                sync_experts(root)
                self.assertEqual(len(tx.call_args_list[2].args[1]["entries"]),1)
                sync_experts(root)
                self.assertEqual(tx.call_count,4)
