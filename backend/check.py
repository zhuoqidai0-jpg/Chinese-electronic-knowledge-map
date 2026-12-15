"""Offline acceptance checks on a temporary database only."""

import os
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from app import corpus as c
from app.main import app


def check():
    for key in ("DATABASE_URL", "CHAT_MODEL", "ELECTRO_VECTOR_URI", "NEO4J_URI"):
        os.environ.pop(key, None)
    os.environ["ADMIN_TOKEN"] = "test"
    client = TestClient(app)
    c.build()
    c.build()
    from app.merge import load

    load()
    from app.exercises import classify

    classify()
    classify()
    stats = client.get("/api/stats").json()
    print(stats)
    assert stats["原词头"] == 4719
    key = c.uid("变压器")
    for name in ["transformer", "变压器"]:
        assert client.get("/api/search", params={"q": name}).json()[0]["id"] == key
    g = client.get("/api/graph/" + key).json()
    e = next(edge for edge in g["edges"] if edge["rel"] == "依据原理")
    ref = e["refs"][0]
    assert client.get("/api/source/" + ref).json()["page"] == 240
    ask = lambda question: client.post("/api/ask", json={"question": question}).json()
    assert ask("变压器的工作原理是什么？")["status"] == "matched"
    phase = ask("三相电路")
    assert phase["model"] == "retrieval"
    assert not any("154-9" in x or "习题关联" in x for x in phase["facts"])
    assert not any(x["exercise"] for x in phase["sources"])
    assert stats["习题关联"] > 0
    from app.review import annotation, figures, DEVICES

    assert figures("电力二极管额定电流公式")[0]["slug"] == "current"
    assert figures("三相电压求和")[0]["page"] == 127
    assert "五层" in DEVICES["DIAC"]
    assert "相电流" in client.get("/api/source/3d26e6a3cf-125-11").json()["text"]
    assert "U1U2" in client.get("/api/source/3d26e6a3cf-125-20").json()["text"]
    assert phase["exercises"]
    assert (
        annotation(dict(id="2b95c6510fa6d916-16-0", page=16, text="品闸管"))["text"]
        == "晶闸管"
    )
    assert ask("zzzzz12345")["status"] == "empty"
    assert client.get("/api/admin/edge").status_code == 403
    client.headers.update({"Authorization": "Bearer test"})
    for fmt in ["xlsx", "csv", "json"]:
        assert client.get("/api/export/" + fmt).is_success
    change = lambda kind, r, preview=False: client.post(
        "/api/admin", json=dict(kind=kind, records=[r], reason="测试", preview=preview)
    )
    assert change("edge", dict(e, b="missing")).status_code == 422
    new = dict(book="测试", chapter="例", edition="1", page=1, text="测试材料")
    assert change("source", new, True).json()["changed"] == 1
    assert change("source", new).json()["changed"] == 1
    assert change("source", new).json()["changed"] == 0
    assert change("source", dict(id=ref, active=False)).is_success
    assert client.get("/api/source/" + ref).status_code == 404
    assert all(s["id"] != ref for s in ask("变压器的工作原理是什么？")["sources"])
    assert e["id"] not in {x["id"] for x in client.get("/api/export/json").json()}
    assert len(client.get("/api/admin/audit?q=测试").json()) == 2
    print("PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        c.DB = Path(folder) / "check.db"
        check()
