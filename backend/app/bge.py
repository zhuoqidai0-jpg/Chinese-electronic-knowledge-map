"""Offline BGE-small-zh-v1.5 ONNX index. Keep model versions separate."""

import os
import time
from functools import lru_cache
from pathlib import Path
from .corpus import uid, rows, connect, DATA, json


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    directory = Path(os.environ["BGE_HOME"])
    tok = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tok.enable_truncation(max_length=512)
    tok.enable_padding()
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = int(os.getenv("BGE_THREADS", "3"))
    cfg.inter_op_num_threads = 1
    cfg.add_session_config_entry("session.intra_op.allow_spinning", "0")
    session = ort.InferenceSession(
        str(directory / "model_quantized.onnx"), cfg, providers=["CPUExecutionProvider"]
    )
    return tok, session


def encode(texts):
    import numpy as np

    tok, session = encoder()
    inputs = tok.encode_batch(texts)
    ids = np.array([x.ids for x in inputs], dtype=np.int64)
    mask = np.array([x.attention_mask for x in inputs], dtype=np.int64)
    v = session.run(
        None,
        dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)),
    )[0][:, 0, :]
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


@lru_cache(maxsize=512)
def query(text):
    return encode(["为这个句子生成表示以用于检索相关文章：" + text])[0].tolist()


def build():
    from pymilvus import MilvusClient

    db = MilvusClient(os.environ["ELECTRO_VECTOR_URI"])
    if not db.has_collection("passages"):
        db.create_collection(
            collection_name="passages", dimension=512, metric_type="COSINE"
        )
    db.load_collection("passages")
    with connect() as run:
        items = {s["id"]: s for s in rows(run, "source") if s["active"]}
    for path in (DATA / "supplement").glob("*.jsonl"):
        for line in path.read_text("utf8").splitlines():
            s = json.loads(line)
            items.setdefault(s["id"], s)
    todo = []
    checkpoint = Path(os.environ["ELECTRO_VECTOR_URI"] + ".completed")
    done = (
        set(checkpoint.read_text().splitlines())
        if checkpoint.exists() and db.get_collection_stats("passages")["row_count"]
        else set()
    )
    for s in items.values():
        if s["id"] + " " + uid(s["text"]) not in done:
            todo.append(s)
    todo.sort(key=lambda x: len(x["text"]))
    print("pending", len(todo), flush=True)
    start = time.perf_counter()
    for base in range(0, len(todo), 256):
        data = []
        for offset in range(base, min(base + 256, len(todo)), 12):
            part = todo[offset : min(offset + 12, base + 256)]
            vectors = encode([x["text"].replace("\n", "") for x in part])
            data.extend(
                dict(
                    id=int(uid(x["id"])[:15], 16),
                    key=x["id"],
                    digest=uid(x["text"]),
                    vector=v.tolist(),
                )
                for x, v in zip(part, vectors)
            )
        db.upsert(collection_name="passages", data=data)
        with checkpoint.open("a") as f:
            for r in data:
                print(r["key"], r["digest"], file=f)
        print(base + len(data), round(time.perf_counter() - start, 2), flush=True)
    db.flush("passages")
    print(db.get_collection_stats("passages"), flush=True)
    db.close()


if __name__ == "__main__":
    build()
