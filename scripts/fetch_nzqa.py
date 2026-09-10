#!/usr/bin/env python3
"""Download NZQA past exam papers + assessment schedules and extract text.

Usage:
  /tmp/pdfenv/bin/python scripts/fetch_nzqa.py <standard> [<standard> ...]

For each standard, downloads the latest exam paper (exm), resource booklet (res),
and assessment schedule (ass) PDFs from NZQA, extracts text with pymupdf, and
writes .txt files under data/nzqa/<standard>/.

NZQA blocks automated downloads with a plain curl UA; use a browser UA.
"""
import os
import re
import sys
import urllib.request

import pymupdf

BASE = "https://www.nzqa.govt.nz"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Standard -> (subject, level) for the search page that lists its PDFs
SUBJECTS = {
    "91946": ("Mathematics", "01"),
    "91947": ("Mathematics", "01"),
    "91920": ("Science", "01"),
    "91921": ("Science", "01"),
    "91922": ("Science", "01"),
    "91923": ("Science", "01"),
    "91924": ("Science", "01"),
    "92046": ("Physics", "01"),
    "92047": ("Physics", "01"),
}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def list_pdfs(std: str) -> list[str]:
    subj, lvl = SUBJECTS[std]
    url = f"https://www.nzqa.govt.nz/ncea/assessment/search.do?query={subj}&view=exams&level={lvl}"
    html = fetch(url).decode("utf-8", "replace")
    hrefs = re.findall(r'href="(/nqfdocs/[^"]+\.pdf)"', html)
    return sorted({h for h in hrefs if std in h})


def main(stds: list[str]) -> None:
    out_root = os.path.join(os.path.dirname(__file__), "..", "data", "nzqa")
    for std in stds:
        outdir = os.path.join(out_root, std)
        os.makedirs(outdir, exist_ok=True)
        print(f"=== {std} ===")
        for href in list_pdfs(std):
            name = os.path.basename(href)
            pdf_path = os.path.join(outdir, name)
            txt_path = os.path.join(outdir, name.replace(".pdf", ".txt"))
            if os.path.exists(txt_path):
                print(f"  (cached) {name}")
                continue
            url = BASE + href
            try:
                data = fetch(url)
            except Exception as e:
                print(f"  FAIL {name}: {e}")
                continue
            with open(pdf_path, "wb") as f:
                f.write(data)
            doc = pymupdf.open(stream=data, filetype="pdf")
            text = "\n\n".join(page.get_text() for page in doc)
            with open(txt_path, "w") as f:
                f.write(text)
            print(f"  OK {name} ({len(data)} bytes, {doc.page_count} pages)")


if __name__ == "__main__":
    main(sys.argv[1:] or list(SUBJECTS))
