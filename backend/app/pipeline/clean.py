"""Conservative normalization with source coordinates and an audit trail."""

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from pypdf import PdfReader

VERSION = "v1"


def normalize(value: str) -> str:
    # Compatibility normalization changes exponents, subscripts and unit symbols.
    text = unicodedata.normalize("NFC", value).replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip(" \t") for line in text.split("\n")).strip(" \t\n\ufeff")


def table(path, sheet):
    if path.suffix.lower() == ".xlsx":
        workbook = load_workbook(path, read_only=True)
        try:
            if not sheet and len(workbook.sheetnames) > 1:
                raise ValueError("多个工作表，请通过 --sheet 指定")
            worksheet = workbook[sheet] if sheet else workbook.active
            yield from worksheet.values
        finally:
            workbook.close()
    elif path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            yield from csv.reader(stream, strict=True)
    else:
        raise ValueError("词表支持 XLSX 或 UTF-8 CSV")


def terms(path, column, sheet=None):
    rows = table(path, sheet)
    header = next(rows, ())
    if header.count(column) != 1:
        raise ValueError(f"需要唯一列名 {column!r}，现有表头 {header}")
    index = header.index(column)
    seen = {}
    for number, row in enumerate(rows, 2):
        value = row[index] if index < len(row) else None
        raw = "" if value is None else str(value)
        clean = re.sub(r"[ \t\u3000]+", " ", normalize(raw)).strip()
        flags = []
        if not clean:
            flags.append("empty")
        elif not isinstance(value, str) or clean.startswith("=") or "\n" in clean or "�" in clean:
            flags.append("review")
        elif clean in seen:
            flags.append("duplicate_candidate")
        else:
            seen[clean] = number
        yield dict(row=number, raw=raw, clean=clean, flags=flags,
                   first_row=seen.get(clean), cells=list(row))


def pages(path):
    if path.suffix.lower() == ".pdf":
        for page in PdfReader(path).pages:
            try:
                yield page.extract_text()
            except Exception as error:
                yield error
    elif path.suffix.lower() == ".txt":
        yield from path.read_bytes().decode("utf-8-sig").split("\f")
    else:
        raise ValueError("教材支持 PDF 或用换页符分隔的 UTF-8 TXT")


def textbook(path):
    for number, page in enumerate(pages(path), 1):
        failed = isinstance(page, Exception)
        raw = "" if failed else page
        clean = normalize(raw)
        flags = []
        if failed:
            flags.append("extraction_failed")
        elif not clean.strip():
            flags.append("needs_ocr")
        elif "�" in clean or len(clean.strip()) < 20:
            flags.append("review")
        yield dict(page=number, raw=raw, clean=clean, flags=flags,
                   error=type(page).__name__ if failed else None)


def run(source: Path, output: Path, column=None, sheet=None):
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    metadata = dict(sha256=digest, column=column, sheet=sheet, version=VERSION)
    key = hashlib.sha256(json.dumps(metadata).encode()).hexdigest()
    destination = output / key
    output.mkdir(parents=True, exist_ok=True)
    counts = {}
    total = 0
    records = terms(source, column, sheet) if column else textbook(source)
    with TemporaryDirectory(dir=output) as temporary:
        batch = Path(temporary) / "batch"
        batch.mkdir()
        with (batch / "records.jsonl").open("w", encoding="utf-8") as stream:
            for record in records:
                total += 1
                for flag in record["flags"]:
                    counts[flag] = counts.get(flag, 0) + 1
                stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        if not total:
            raise ValueError("没有数据记录")
        metadata.update(source=source.name, total=total, issues=counts)
        (batch / "report.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if not destination.exists():
            batch.rename(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--column", help="指定词头列名时按词表处理")
    parser.add_argument("--sheet")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[3] / "data/clean")
    args = parser.parse_args()
    print(run(args.source, args.output, args.column, args.sheet))
