"""Extract the Chinese–Lao upper volume, cross-checking both page systems."""

import argparse
import csv
import json
import re
import time
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

HEAD = re.compile(r"(?:^[一-龥]\n[^\n一-龥]{1,10}\n)+", re.M)
INDEX = re.compile(r"^(.+?) (\d+)$", re.M)


def extract(pages):
    if len(pages) != 607:
        raise ValueError("本规则仅适用 607 页上册")
    body = {}
    for page, text in enumerate(pages[6:580], 7):
        for match in HEAD.finditer(text):
            parts = match.group().splitlines()
            key = ("".join(parts[::2]), page - 6)
            if key in body:
                raise ValueError(f"正文同页重复，请核查 {key}")
            body[key] = " ".join(parts[1::2])
    rows = []
    for index_page, text in enumerate(pages[580:], 581):
        for match in INDEX.finditer(text):
            term, number = match.groups()
            printed = int(number)
            rows.append(dict(id=len(rows) + 1, term=term, pinyin=body.get((term, printed)),
                             printed_page=printed, pdf_page=printed + 6, index_page=index_page,
                             index_line=text.count("\n", 0, match.start()) + 1))
    if not rows or Counter((r["term"], r["printed_page"]) for r in rows) != Counter(body.keys()):
        raise ValueError("正文和索引不一致，需核查")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    rows = extract([p.extract_text() for p in PdfReader(args.source).pages])
    counts = Counter(r["term"] for r in rows)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, records in [("terms", rows), ("duplicates", [r for r in rows if counts[r["term"]] > 1])]:
        with (args.output / f"{name}.csv").open("w", newline="", encoding="utf-8-sig") as output:
            writer = csv.DictWriter(output, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(records)
    report = dict(source=args.source.name, rows=len(rows), names=len(counts),
                  elapsed_seconds=round(time.perf_counter() - start, 2))
    (args.output / "dictionary.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
