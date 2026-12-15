"""Build normalized, int8 quantized local Ollama embeddings for offline transfer."""

import urllib.request
import struct
from .corpus import DATA, connect, rows, uid, dump, json


def build():
    with connect() as run:
        items = [s for s in rows(run, "source") if s["active"]]
    with (DATA / "vectors.bin").open("wb") as f:
        encode(items, f)


def encode(items, f):
    for start in range(0, len(items), 32):
        group = items[start : start + 32]
        payload = dump(
            dict(
                model="mxbai-embed-large",
                keep_alive="2h",
                input=[s["text"] for s in group],
            )
        )
        req = urllib.request.Request(
            "http://127.0.0.1:11576/api/embed",
            payload.encode(),
            headers={"Content-Type": "application/json"},
        )
        vectors = json.load(urllib.request.urlopen(req, timeout=90))["embeddings"]
        for s, v in zip(group, vectors, strict=True):
            scale = max(map(abs, v)) or 1
            f.write(
                struct.pack(
                    "<48s16s1024b",
                    s["id"].encode(),
                    uid(s["text"]).encode(),
                    *(round(x * 127 / scale) for x in v)
                )
            )
        if start % 512 == 0:
            print(start, flush=True)


if __name__ == "__main__":
    build()
