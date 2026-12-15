"""Resumable textbook OCR, one process per worker and one cache per PDF."""

import base64
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from pypdf import PdfReader
from .circuits import clean_page
from ..corpus import DATA, dump


def render(source, folder):
    import pypdfium2 as pdfium
    import io

    doc = pdfium.PdfDocument(source)
    for i, page in enumerate(doc, 1):
        if (folder / f"{i}.json").exists():
            continue
        bitmap = page.render(scale=1680 / max(page.get_size()), grayscale=True)
        img = bitmap.to_pil()
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=90)
        yield i, out.getvalue()
        bitmap.close()
        page.close()


def scan(src):
    with src.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest == json.loads((DATA / "book.json").read_text("utf8"))["sha256"]:
        return
    folder = DATA.parent / "library" / digest[:16]
    folder.mkdir(parents=True, exist_ok=True)
    doc = PdfReader(src)
    sample = doc.pages[18]
    standard = sample.rotation == 90 and len(sample["/Resources"]["/XObject"]) == 1
    count = len(doc.pages)
    meta = dict(book=src.name, sha256=digest, pages=count)
    (folder / "manifest.json").write_text(dump(meta), encoding="utf8")
    if all((folder / f"{i}.json").exists() for i in range(1, count + 1)):
        return

    def images():
        for i, p in enumerate(doc.pages, 1):
            if (folder / f"{i}.json").exists():
                continue
            objects = list(p["/Resources"]["/XObject"].get_object().values())
            if (
                p.rotation != 90
                or len(objects) != 1
                or objects[0].get_object()["/Filter"] != "/DCTDecode"
            ):
                raise ValueError(f"page {i} needs rendering")
            yield i, objects[0].get_object().get_data()

    script = Path(__file__).with_name("windows.ps1").read_text("utf8")
    if not standard:
        if "render" not in sys.argv:
            return
        script = script.replace(
            "$img.RotateFlip([Drawing.RotateFlipType]::Rotate90FlipNone)", ""
        )
    command = [
        "powershell.exe",
        "-NoProfile",
        "-EncodedCommand",
        base64.b64encode(script.encode("utf-16-le")).decode(),
    ]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for i, image in images() if standard else render(src, folder):
            proc.stdin.write(base64.b64encode(image) + b"\n")
            proc.stdin.flush()
            resp = proc.stdout.readline()
            if not resp:
                raise RuntimeError(f"OCR failed {i}")
            raw = base64.b64decode(resp.strip(), validate=True).decode()
            clean, _ = clean_page(raw, 0)
            temp = folder / f"{i}.tmp"
            temp.write_text(dump(dict(page=i, raw=raw, clean=clean)), encoding="utf8")
            temp.replace(folder / f"{i}.json")
            if i % 100 == 0:
                print(src.name, i, flush=True)
    print("done", src.name, count, flush=True)


if __name__ == "__main__":
    files = list((DATA.parent / "book_pdf").glob("*.pdf"))
    files.sort(
        key=lambda f: (
            not f.name.startswith(
                ("电机", "电工", "电气", "发电", "变电", "智能", "电力", "电能")
            ),
            f.stat().st_size,
        )
    )
    with concurrent.futures.ProcessPoolExecutor(int(os.getenv("OCR_JOBS", 5))) as pool:
        tasks = {pool.submit(scan, f): f for f in files}
        for future in concurrent.futures.as_completed(tasks):
            if future.exception():
                print("FAILED", tasks[future], future.exception(), flush=True)
