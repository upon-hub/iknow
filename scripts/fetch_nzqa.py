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

# Standard -> (subject, level) for the search page that lists its PDFs.
# Subject names must match NZQA's search.do query values.
# Level is two-digit: 01, 02, 03.
SUBJECTS = {
    # Level 1 (new, live 2024 reform)
    "91946": ("Mathematics", "01"),
    "91947": ("Mathematics", "01"),
    "91920": ("Science", "01"),
    "91921": ("Science", "01"),
    "91922": ("Science", "01"),
    "91923": ("Science", "01"),
    "91924": ("Science", "01"),
    "92046": ("Physics", "01"),
    "92047": ("Physics", "01"),
    # Level 2 — Mathematics & Statistics
    "91260": ("Mathematics", "02"),
    "91261": ("Mathematics", "02"),
    "91262": ("Mathematics", "02"),
    "91264": ("Mathematics", "02"),
    "91267": ("Mathematics", "02"),
    # Level 2 — Physics
    "91168": ("Physics", "02"),
    "91170": ("Physics", "02"),
    "91171": ("Physics", "02"),
    "91173": ("Physics", "02"),
    # Level 2 — Science (Biology / Chemistry / Earth & Space)
    "91153": ("Biology", "02"),
    "91156": ("Biology", "02"),
    "91157": ("Biology", "02"),
    "91164": ("Chemistry", "02"),
    "91191": ("Earth and Space Science", "02"),
    "91192": ("Earth and Space Science", "02"),
    "91193": ("Earth and Space Science", "02"),
    # Level 3 — Mathematics & Statistics
    "91577": ("Mathematics", "03"),
    "91578": ("Mathematics", "03"),
    "91580": ("Mathematics", "03"),
    "91581": ("Mathematics", "03"),
    "91582": ("Mathematics", "03"),
    "91585": ("Mathematics", "03"),
    "91586": ("Mathematics", "03"),
    # Level 3 — Physics
    "91521": ("Physics", "03"),
    "91523": ("Physics", "03"),
    "91524": ("Physics", "03"),
    "91526": ("Physics", "03"),
    # Level 3 — Science (Biology / Chemistry / Earth & Space)
    "91603": ("Biology", "03"),
    "91390": ("Chemistry", "03"),
    "91413": ("Earth and Space Science", "03"),
    "91414": ("Earth and Space Science", "03"),
}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def list_pdfs(std: str) -> list[str]:
    subj, lvl = SUBJECTS[std]
    from urllib.parse import quote
    q = quote(subj)
    url = f"https://www.nzqa.govt.nz/ncea/assessment/search.do?query={q}&view=exams&level={lvl}"
    html = fetch(url).decode("utf-8", "replace")
    hrefs = re.findall(r'href="(/nqfdocs/[^"]+\.pdf)"', html)
    return sorted({h for h in hrefs if std in h})


def list_schedules(std: str) -> list[str]:
    """Assessment schedules live at /nqfdocs/ncea-resource/schedules/YYYY/<std>-ass-YYYY.pdf
    and are NOT listed on the search page. Probe recent years."""
    years = [2021, 2022, 2023, 2024, 2025]
    found = []
    for y in years:
        href = f"/nqfdocs/ncea-resource/schedules/{y}/{std}-ass-{y}.pdf"
        url = BASE + href
        try:
            req = urllib.request.Request(url, headers=UA, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200:
                    found.append(href)
        except Exception:
            continue
    return found


def main(stds: list[str]) -> None:
    out_root = os.path.join(os.path.dirname(__file__), "..", "data", "nzqa")
    for std in stds:
        outdir = os.path.join(out_root, std)
        os.makedirs(outdir, exist_ok=True)
        print(f"=== {std} ===")
        try:
            pdfs = list_pdfs(std)
        except Exception as e:
            print(f"  LIST FAIL: {e}")
            continue
        if not pdfs:
            print(f"  (no PDFs found)")
        for href in pdfs:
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
        # Assessment schedules (marking schedules)
        for href in list_schedules(std):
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
