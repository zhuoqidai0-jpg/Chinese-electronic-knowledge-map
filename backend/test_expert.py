"""Exercise expert APIs against two isolated, disposable SQLite databases."""
import base64
import os
import tempfile
from pathlib import Path
from threading import Lock
from unittest import TestCase, mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import corpus, data_processing as dp, expert, expert_pages, publication
from app.main import admin, app as service


class ExpertAPI(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self._fixture_dir = tmp.name
        self.enterContext(mock.patch.object(corpus, "DB", root / "test.db"))
        (root / "out").mkdir()
        self.enterContext(mock.patch.object(dp, "DATA", root / "out"))
        self.enterContext(mock.patch.dict(os.environ, ADMIN_TOKEN="test-key", DATABASE_URL=""))
        app = FastAPI()
        app.include_router(expert.expert_router(admin, Lock()))
        self.client = self.enterContext(TestClient(app))
        self.auth = {"Authorization": "Bearer test-key"}
        self.url = "/api/processing/expert"
        self.source = dict(id="0123456789abcdef-10-0", book="教材甲.pdf", page=10, chapter="第2章",
                           edition="第3版", active=True, text="器件甲具有特性乙。")
        self.other = dict(self.source, book="教材乙.pdf", page=20, id="abcdef0123-20-0")
        self.sources = {s["id"]: s for s in (self.source, self.other)}
        with corpus.connect() as run:
            run("create table records(kind text,id text,body text,primary key(kind,id))")
            for s in self.sources.values():
                corpus.add(run, "source", s)
        with dp.queue() as db:
            dp.sync(db, self.sources.values())
            lease = dp.claim(db)
            self.job = lease["passages"][0]["id"]
            item = dict(kind="疑点", subject="器件甲", value="是否有条件", predicate="",
                        condition="", quote="器件甲具有特性乙")
            ordinary = dict(item, kind="定义", value="特性乙")
            dp.finish(db, lease["token"], {self.job: [item, ordinary]})
            self.key = dp.validated(item, self.source["text"])[0]
            self.normal = dp.validated(ordinary, self.source["text"])[0]
            self.issue = dict(job=self.job, item=item, book=self.source["book"], page=10,
                              review=dict(status="专家复核", answer="适用范围存疑",
                                          basis="图例", question="需要什么条件？"))
            self.assertEqual(expert.import_issues(db, [self.issue])["added"], 1)

    def get(self, suffix=""):
        res = self.client.get(self.url + suffix, headers=self.auth)
        self.assertEqual(res.status_code, 200, res.text[:180])
        return res.json()

    def post(self, action, payload, status=200):
        res = self.client.post(f"{self.url}/{action}", headers=self.auth, json=payload)
        self.assertEqual(res.status_code, status, res.text[:180])
        return res.json()

    def detail(self, key=None):
        return self.get("?state=all&q=" + (key or self.key))["items"][0]

    def sign(self, key=None, **changes):
        item = self.detail(key)
        payload = dict(key=item["id"], version=item["version"], note="已对照原页",
                       state="corrected", statement="在指定条件下成立",
                       source=self.source["id"], reviewer="审读人甲")
        self.post("decision", payload | changes)
        return self.detail(key)

    def test_standalone_expert_key_is_limited_to_expert_routes(self):
        secret = "ex_fixture"
        self.auth = {"X-Expert-Key": secret}
        with mock.patch.dict(os.environ, EXPERT_TOKEN="", ADMIN_TOKEN=""):
            self.assertEqual(self.client.get(self.url, headers=self.auth).status_code, 403)
        with mock.patch.dict(os.environ, EXPERT_TOKEN=secret, ADMIN_TOKEN=""):
            self.assertEqual(self.client.get(self.url, headers={"X-Expert-Key": "ex_wrong"}).status_code, 403)
            self.assertEqual(self.client.get(self.url, headers={"Authorization": "Bearer " + secret}).status_code, 403)
            self.assertEqual(self.get()["counts"]["expert"], 1)
            self.assertTrue(self.sign()["ready"])
            preview = self.post("publish", dict(keys=[self.key]))
            self.assertEqual(preview["count"], 1)
            # Do not start the production lifespan or its optional index clients.
            client = TestClient(service)
            self.addCleanup(client.close)
            for route in ("/api/admin/source", "/api/processing", "/api/export/csv"):
                self.assertEqual(client.get(route, headers=self.auth).status_code, 403)

    def test_admin_and_idempotent_import(self):
        for endpoint in ("", "/batches"):
            self.assertEqual(self.client.get(self.url + endpoint).status_code, 403)
        for action in ("decision", "publish", "withdraw"):
            self.assertEqual(self.client.post(self.url + "/" + action, json={}).status_code, 403)
        overview = self.get()
        self.assertEqual(overview["counts"]["expert"], 1)
        self.assertEqual(overview["counts"]["pending"], 2)
        self.assertEqual(len(overview["items"][0]["sources"]), 2)
        self.assertEqual(self.get("?q=需要什么条件&book=教材甲.pdf")["total"], 1)
        self.assertEqual(self.get("?q=需要什么条件&book=教材丙.pdf")["total"], 0)
        with dp.queue() as db:
            self.assertEqual(expert.import_issues(db, [self.issue])["unchanged"], 1)
            with self.assertRaises(ValueError):
                dp.decide(db, self.key, "approved", "绕过专家")
            for wrong in (dict(page=99), dict(item=dict(self.issue["item"], value="伪造")),
                          dict(review=dict(self.issue["review"], status="原图确认"))):
                with self.assertRaises(ValueError):
                    expert.import_issues(db, [self.issue | wrong])
        rejected = self.sign(state="rejected", statement="", source="")
        self.assertFalse(rejected["ready"])
        self.assertEqual(self.get()["total"], 0)
        with dp.queue() as db:
            expert.import_issues(db, [self.issue])
            self.assertEqual(publication.prepare(db, self.source["book"], self.sources), [])
        self.assertEqual(self.get("?state=rejected")["total"], 1)
        self.post("publish", dict(keys=[self.key]), 409)

    def test_revision_and_explicit_final_text(self):
        item = self.detail()
        payload = dict(key=self.key, version=item["version"], state="approved",
                       source=self.source["id"], note="理由", statement="结论")
        for change in (dict(statement=" "), dict(note=" "), dict(source="missing")):
            self.post("decision", payload | change, 422)
        self.post("decision", payload)
        self.post("decision", payload, 409)
        first = self.post("publish", dict(keys=[self.key]))
        signed = self.sign(source=self.other["id"])
        self.assertTrue(signed["ready"])
        self.assertEqual([e["statement"] for e in signed["history"]], ["在指定条件下成立", "结论"])
        self.post("publish", dict(keys=[self.key], confirm=first["token"]), 409)
        self.assertEqual(self.get("/batches")["total"], 0)
        with dp.queue() as db:
            self.assertEqual(publication.prepare(db, self.other["book"], self.sources), [])
        self.post("publish", dict(keys=[self.key, self.normal]), 409)
        self.post("publish", dict(keys=[self.key, self.key]), 422)
        selected = self.post("publish", dict(keys=[self.key]))
        self.assertEqual(selected["items"][0]["ref"], self.other["id"])
        self.assertEqual(selected["items"][0]["text"], signed["statement"])

    def test_import_only_the_original_referred_pdf_page(self):
        folder = dp.DATA.parent / "expert_pages"
        sample = dict(book=self.source["book"], page=10, sha256="0123456789abcdef" * 4,
                      jpeg=base64.b64encode(b"\xff\xd8\xffdata\xff\xd9").decode("ascii"))
        with dp.queue() as db, corpus.connect() as run:
            for invalid in (dict(page=11), dict(sha256="0" * 64), dict(jpeg="abcd"),
                            dict(book=self.other["book"], page=20, sha256="abcdef0123" + "0" * 54)):
                with self.assertRaises(ValueError):
                    expert_pages.save(db, run, sample | invalid, folder)
            self.assertFalse(folder.exists())
            self.assertTrue(expert_pages.save(db, run, sample, folder))
            self.assertFalse(expert_pages.save(db, run, sample, folder))
        self.assertEqual(len(list(folder.iterdir())), 1)

    def test_private_page_is_bound_to_the_referred_source_and_active_evidence(self):
        home = dp.DATA.parent / "expert_pages"
        if home != Path(self._fixture_dir) / "expert_pages":
            self.fail("fixture data escaped isolated test folder")
        home.mkdir(exist_ok=True)
        source = self.source["id"]
        path = self.url + "/" + self.key + "/page/" + source
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.get(path, headers=self.auth).status_code, 404)
        (home / "0123456789abcdef-10.jpg").write_bytes(b"test page")
        (home / "abcdef0123-20.jpg").write_bytes(b"other page")
        self.assertEqual([s["id"] for s in self.detail()["sources"] if s["has_image"]], [source])
        resp = self.client.get(path, headers=self.auth)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b"test page")
        self.assertEqual(resp.headers["cache-control"], "private, no-store")
        for wrong in (path.replace(self.key, self.normal), path.replace(source, self.other["id"])):
            self.assertEqual(self.client.get(wrong, headers=self.auth).status_code, 404)
        with corpus.connect() as run:
            run("update records set body=? where kind='source' and id=?",
                (corpus.dump(dict(self.source, active=False)), source))
        self.assertEqual(self.client.get(path, headers=self.auth).status_code, 404)

    def test_later_referral_survives_a_legacy_rejection_or_publication(self):
        with dp.queue() as db:
            db.execute("update items set state='rejected' where id=?", (self.key,))
        self.assertEqual(self.get()["total"], 1)
        with corpus.connect() as run:
            corpus.add(run, "knowledge", dict(id=self.key, batch="a" * 64))
        self.assertEqual(self.get()["total"], 1)
        self.assertEqual(self.get()["counts"]["published"], 1)

    def test_publish_selected_only_and_guard_whole_batch_withdraw(self):
        self.sign()
        self.sign(self.normal, state="approved")
        one = dict(keys=[self.key])
        two = dict(keys=[self.normal, self.key])
        solo = self.post("publish", one)
        preview = self.post("publish", two)
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["count"], 2)
        self.assertEqual(self.get("?state=ready")["total"], 2)
        self.post("publish", one | dict(confirm=preview["token"]), 409)
        self.assertTrue(self.post("publish", two | dict(confirm=preview["token"]))["applied"])
        self.post("publish", two | dict(confirm=preview["token"]), 409)
        self.assertEqual(self.get("?state=published")["total"], 2)
        item = self.detail()
        self.post("decision", dict(key=self.key, version=item["version"], state="rejected",
                                   note="不能静默替换"), 409)
        batch = self.get("/batches")["items"][0]
        self.assertEqual(batch["count"], 2)
        self.assertEqual(batch["batch"], preview["batch"])
        with corpus.connect() as run:
            self.assertEqual(len(list(publication.active_records(run, self.sources))), 2)
        request = dict(batch=batch["batch"])
        undo = self.post("withdraw", request)
        self.assertEqual(undo["count"], 2)
        request.update(confirm=undo["token"])
        self.post("withdraw", request, 422)
        self.assertTrue(self.post("withdraw", request | dict(note="有待修订"))["applied"])
        self.post("publish", one | dict(confirm=solo["token"]), 409)
        self.assertEqual(self.get("?state=ready")["total"], 2)
        with corpus.connect() as run:
            audit = corpus.rows(run, "audit")
            self.assertEqual(audit[-1]["note"], "有待修订")
            self.assertNotIn("previous", audit[-1])
            archived = corpus.rows(run, "knowledge_archive")
            self.assertEqual(len(archived), 2)
            self.assertEqual({x["event"] for x in archived}, {audit[-1]["id"]})
            self.assertEqual({x["previous"]["id"] for x in archived}, {self.key, self.normal})
            self.assertFalse(corpus.rows(run, "knowledge"))
        self.post("publish", two | dict(confirm=preview["token"]), 409)
        fresh = self.post("publish", two)
        self.post("publish", two | dict(confirm=fresh["token"]))
        self.post("withdraw", request | dict(note="过期请求"), 409)

    def test_removed_or_changed_source_blocks_stale_publication(self):
        self.sign()
        preview = self.post("publish", dict(keys=[self.key]))
        with corpus.connect() as run:
            run("update records set body=? where kind='source' and id=?",
                (corpus.dump(dict(self.source, active=False)), self.source["id"]))
        detail = self.detail()
        self.assertTrue(detail["stale"])
        self.assertFalse(detail["ready"])
        self.assertEqual(self.get()["total"], 1)
        self.post("publish", dict(keys=[self.key], confirm=preview["token"]), 409)
        self.sign(source=self.other["id"])
        with dp.queue() as db:
            dp.sync(db, [self.other])
        self.assertTrue(self.detail()["stale"])
        self.post("publish", dict(keys=[self.key]), 409)

    def test_withdraw_one_legacy_statement_revise_and_publish_without_revival(self):
        # Use a large old batch to ensure a single correction never removes its peers.
        with dp.queue() as db, corpus.connect() as run:
            dp.import_reviews(db, [dict(
                item=self.normal, verdict="保留", statement="机器原稿", basis="历史记录",
                source=self.source["id"], evidence_hash=dp.evidence_hash(db, self.normal))])
            original = publication.prepare(db, self.source["book"], self.sources, run)
            full = original + [dict(original[0], id=dp.digest(str(i))) for i in range(2143)]
            batch = dp.digest(corpus.dump(full))
            publication.publish(run, full, batch)
        self.assertEqual(self.get("/batches")["items"][0]["count"], 2144)
        one = dict(batch=batch, key=self.normal)
        preview = self.post("withdraw", one)
        self.assertEqual(preview["count"], 1)
        self.post("withdraw", dict(batch=batch, confirm=preview["token"], note="范围不符"), 409)
        self.post("withdraw", dict(one, confirm=preview["token"], note="修订此条"))
        self.assertEqual(self.get("/batches")["items"][0]["count"], 2143)
        with dp.queue() as db, corpus.connect() as run:
            self.assertFalse(publication.prepare(db, self.source["book"], self.sources, run))
            with self.assertRaisesRegex(ValueError, "withdrawn"):
                publication.publish(run, original, dp.digest(corpus.dump(original)))
        self.sign(self.normal, statement="修订后的人工终稿")
        choice = dict(keys=[self.normal])
        token = self.post("publish", choice)["token"]
        self.post("publish", dict(choice, confirm=token))
        self.assertEqual(self.detail(self.normal)["published"]["text"], "修订后的人工终稿")
        self.assertEqual([x["count"] for x in self.get("/batches")["items"]], [1, 2143])
