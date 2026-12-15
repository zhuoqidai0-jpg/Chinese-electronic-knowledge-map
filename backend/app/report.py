"""Recompute per-book OCR counts, retaining page-level exceptions for review."""

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from .corpus import DATA, chunks


def inspect(manifest):
    m = json.loads(manifest.read_text("utf8"))
    f = manifest.parent

    def read(page):
        return json.loads((f / f"{page}.json").read_text("utf8"))["clean"]

    lengths = [len(read(i)) for i in range(1, m["pages"] + 1)]
    chunkfile = DATA / "supplement" / (f.name + ".jsonl")
    return summary(
        m["book"], m["sha256"], lengths, len(chunkfile.read_text("utf8").splitlines())
    )


def summary(book, digest, lengths, segments):
    return dict(
        book=book,
        sha256=digest,
        pages=len(lengths),
        chars=sum(lengths),
        segments=segments,
        blank_pages=",".join(str(i) for i, n in enumerate(lengths, 1) if n == 0),
        short_pages=",".join(str(i) for i, n in enumerate(lengths, 1) if 0 < n < 40),
    )


if __name__ == "__main__":
    first = json.loads((DATA / "book.json").read_text("utf8"))
    data = [
        summary(
            first["source"],
            first["sha256"],
            [
                len(json.loads(s)["clean"])
                for s in (DATA / "pages.jsonl").read_text("utf8").splitlines()
            ],
            sum(
                1
                for _ in chunks(
                    [
                        json.loads(s)
                        for s in (DATA / "pages.jsonl").read_text("utf8").splitlines()
                    ],
                    first,
                )
            ),
        )
    ]
    with ThreadPoolExecutor(10) as pool:
        data.extend(
            pool.map(inspect, sorted((DATA.parent / "library").glob("*/manifest.json")))
        )
    with (DATA / "ocr-report.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0])
        w.writeheader()
        w.writerows(data)
    print(
        len(data),
        sum(x["pages"] for x in data),
        sum(x["chars"] for x in data),
        sum(x["segments"] for x in data),
    )
