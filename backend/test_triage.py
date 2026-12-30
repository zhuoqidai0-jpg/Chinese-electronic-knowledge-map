import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import triage
from run_campaign import write
from app import campaign, data_processing


class TriageTests(unittest.TestCase):
    def test_expired(self):
        with data_processing.queue(":memory:") as db:
            self.assertTrue(campaign.dispatch(db, "finish", dict(token="lost",error="timeout"))["expired"])
            with self.assertRaises(ValueError):
                campaign.dispatch(db, "finish", dict(token="lost",results={}))

    def test_pages(self):
        self.assertEqual(triage.pages_for([dict(page=1),dict(page=3)],3,1),[1,2,3])
        with self.assertRaises(ValueError):
            triage.pages_for([dict(page=0)],3)

    @patch.dict("os.environ", ELECTRO_PDFS=".")
    def test_filter_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entries = [dict(page=1,job="a",item=dict(subject=s,quote="text")) for s in "abcd"]
            src = root/"batch.json"
            write(src,dict(book="A.pdf",entries=entries+[dict(error="bad")]))
            def review(pdf, group, extra=0):
                return [dict(e,review=dict(status="专家复核" if extra else triage.KINDS[i],
                          question=e["item"]["subject"]+"?",answer="x",basis="y"))
                        for i,e in enumerate(group)]
            with patch.object(triage,"check",side_effect=review) as mock:
                triage.screen(root,src,write)
                triage.screen(root,src,write)
                self.assertEqual(mock.call_count,2)
            self.assertEqual(triage.report(root),2)
            write(root/"resolved.json",[dict(job="a",quote="text",subject="c",reason="checked")])
            self.assertEqual(triage.report(root),1)
            self.assertNotIn("c?",(root/"专家复核.md").read_text("utf8"))
            # Replaying a batch must not duplicate expert requests or restore resolved ones.
            batch = json.loads((root/"screened"/src.name).read_text("utf8"))
            write(root/"screened"/"retry.json", batch)
            snapshot = triage.expert_snapshot(root)
            self.assertEqual(snapshot["issues"], [
                dict(book="A.pdf",page=1,subject="d",quote="text",question="d?",answer="x",basis="y")
            ])
