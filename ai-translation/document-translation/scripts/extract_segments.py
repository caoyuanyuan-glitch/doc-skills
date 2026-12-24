#!/usr/bin/env python3
"""
extract_segments.py - Extract translatable text segments from a document.

Supported inputs: .docx, .xlsx/.xlsm/.xltx/.xltm, .pptx, .txt, .md

Output: a JSON file of segments, one per paragraph/cell/text-shape, in document order:

    {"source_file": "...", "segments": ["段落1", "段落2", ...]}

The agent translates each segment via the Dify MCP, then assembles a `pairs`
JSON ({"order": ..., "pairs": [{"source","target"}, ...]}) and feeds it to
bilingual_export.py. Keep segment text byte-for-byte identical to what is
extracted here so the exporter can match source -> target.

Usage:
    python extract_segments.py <source_file> -o <segments.json>
"""

import argparse
import json
import os
import sys


def is_blank(s):
    return not s or not s.strip()


def extract_docx(path):
    from docx import Document
    doc = Document(path)
    out = []
    for p in doc.paragraphs:
        if not is_blank(p.text):
            out.append(p.text)
    for ti, table in enumerate(doc.tables):
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if not is_blank(p.text):
                        out.append(p.text)
    # headers / footers
    for sec in doc.sections:
        for holder in (sec.header, sec.footer):
            for p in holder.paragraphs:
                if not is_blank(p.text):
                    out.append(p.text)
    return out


def extract_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path)
    out = []
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                if isinstance(v, str) and not is_blank(v):
                    out.append(v)
    return out


def extract_pptx(path):
    import zipfile
    import re
    from xml.etree import ElementTree as ET

    A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    out = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist()
                 if re.match(r"ppt/slides/slide\d+\.xml$", n)]

        def slide_num(n):
            m = re.search(r"slide(\d+)\.xml$", n)
            return int(m.group(1)) if m else 0

        for name in sorted(names, key=slide_num):
            root = ET.fromstring(z.read(name))
            for para in root.iter(A + "p"):
                text = "".join(t.text or "" for t in para.iter(A + "t"))
                if not is_blank(text):
                    out.append(text)
    return out


def extract_text(path):
    _, ext = os.path.splitext(path)
    ext = ext.lower()
    if ext in (".docx",):
        return extract_docx(path)
    if ext in (".xlsx", ".xlsm", ".xltx", ".xltm"):
        return extract_xlsx(path)
    if ext in (".pptx",):
        return extract_pptx(path)
    if ext in (".txt", ".md"):
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [ln.rstrip("\n") for ln in f]
        return [ln for ln in lines if not is_blank(ln)]
    raise ValueError("Unsupported file type: %s" % ext)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Extract translatable segments from a document.")
    ap.add_argument("source", help="source .docx/.xlsx/.pptx/.txt/.md file")
    ap.add_argument("-o", "--output", help="output segments JSON path")
    args = ap.parse_args(argv)

    try:
        segs = extract_text(args.source)
    except ImportError as e:
        print("ERROR: missing dependency: %s" % e, file=sys.stderr)
        print("Install with: python -m pip install python-docx openpyxl",
              file=sys.stderr)
        return 2
    except Exception as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1

    payload = {
        "source_file": os.path.abspath(args.source),
        "segments": segs,
    }
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        print("OK: %d segments -> %s" % (len(segs), args.output))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
