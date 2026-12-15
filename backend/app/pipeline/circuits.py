"""Windows Chinese OCR for the rotated single-JPEG pages in 电路与磁路, third edition."""

import argparse
import base64
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from pypdf import PdfReader


def clean_page(raw, page):
    lines = []
    removed = []
    for i, line in enumerate(raw.splitlines()):
        text = re.sub(r"(?<=[一-龥，。！？；：（）《》、]) +| +(?=[一-龥，。！？；：（）《》、])", "", line.strip())
        if i < 2 and page > 6 and (
            text == str(page - 6) or text == "电路与磁路（第三版）"
            or re.fullmatch(r"第[一二三四五六七八九十]+章.{2,24}", text)
        ):
            removed.append(text)
        elif text:
            lines.append(text)
    return "\n".join(lines), removed


def read_pages(source):
    document = PdfReader(source)
    if len(document.pages) != 244:
        raise ValueError("请使用 244 页第三版")
    script = Path(__file__).with_name("windows.ps1").read_text(encoding="utf8")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    command = ["powershell.exe", "-NoProfile", "-EncodedCommand", encoded]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        for number, page in enumerate(document.pages, 1):
            images = list(page["/Resources"]["/XObject"].get_object().values())
            if page.rotation != 90 or len(images) != 1 or images[0].get_object()["/Filter"] != "/DCTDecode":
                raise ValueError(f"第 {number} 页图像结构不符")
            image = images[0].get_object().get_data()
            process.stdin.write(base64.b64encode(image) + b"\n")
            process.stdin.flush()
            response = process.stdout.readline()
            if not response:
                raise RuntimeError(f"第 {number} 页识别失败")
            yield number, base64.b64decode(response.strip(), validate=True).decode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = time.perf_counter()
    with args.source.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    pages = []
    for number, raw in read_pages(args.source):
        text, removed = clean_page(raw, number)
        pages.append(dict(pdf_page=number, raw=raw, clean=text, removed=removed))
        if number % 50 == 0:
            print(number, time.perf_counter() - start, flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "pages.jsonl").open("w", encoding="utf8") as output:
        for page in pages:
            output.write(json.dumps(page, ensure_ascii=False) + "\n")
    with (args.output / "clean.txt").open("w", encoding="utf-8-sig") as output:
        for page in pages:
            output.write(f"\n【PDF 第 {page['pdf_page']} 页】\n{page['clean']}\n")
    report = dict(source=args.source.name, sha256=digest, engine="Windows OCR",
                  pages=len(pages), empty=[p["pdf_page"] for p in pages if not p["clean"]],
                  chars=sum(len(p["clean"]) for p in pages),
                  elapsed_seconds=round(time.perf_counter() - start, 2))
    (args.output / "book.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
