# -*- coding: utf-8 -*-
"""纯译文 DOCX 原位替换器（覆盖正文、表格、文本框、页眉页脚）。

与 extract_segments.py 的提取范围严格一致：遍历 word/document.xml、
word/header*.xml、word/footer*.xml 中所有 w:p，取段落自身的 w:t 节点
（排除嵌套文本框，文本框内部的 w:p 单独处理），按 pairs 的 source -> target
原位替换文本，保留段落/run 样式、合并单元格与排版。

复用 bilingual_export.py 的 lookup 与 _apply_text_to_nodes：
写入 w:t 时正确设置 xml:space="preserve"，避免 run 边界空格被 Word 吞掉
导致单词粘连。

用法：
  python scripts/docx_replace.py source.docx pairs.json -o out.docx
"""
from __future__ import annotations

import argparse
import io
import os
import re
import sys

from bilingual_export import (
    _DOCX_HEADER_FOOTER_PART_RE,
    _PAGE_NUMBER_ONLY_RE,
    _WORD_NS,
    _apply_text_to_nodes,
    _docx_paragraph_text_nodes,
    _docx_parts_matching,
    _localize_numbering,
    build_translation_map,
    load_pairs,
    make_lookup,
)


def build_docx(source_path, pairs, target_lang=""):
    from docx import Document
    from title_case import apply_fixed_terms, is_title_paragraph, style_name_map, to_sentence_case

    document = Document(source_path)
    lookup = make_lookup(build_translation_map(pairs))
    style_names = style_name_map(document)
    for _part, element in _docx_parts_matching(document, _DOCX_HEADER_FOOTER_PART_RE):
        for para in element.iter(f"{_WORD_NS}p"):
            nodes = _docx_paragraph_text_nodes(para)
            if not nodes:
                continue
            text = "".join(n.text or "" for n in nodes)
            if not text.strip() or _PAGE_NUMBER_ONLY_RE.fullmatch(text.strip()):
                continue
            translated = str(lookup(text) or "").strip()
            if not translated or translated == text:
                continue
            translated = apply_fixed_terms(translated, text)
            if is_title_paragraph(para, style_names, text):
                translated = to_sentence_case(translated, text)
            _apply_text_to_nodes(nodes, translated)
    _localize_numbering(document, target_lang)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(description="原位替换 DOCX 可译文本为纯译文（含文本框/页眉页脚）")
    ap.add_argument("source", help="source .docx file")
    ap.add_argument("pairs", help="JSON file or inline JSON: [{\"source\":\"...\",\"target\":\"...\"}]")
    ap.add_argument("--lang", default="", help="target language code, e.g. en (for numbering localization)")
    ap.add_argument("-o", "--output", default="", help="output path (default: <stem>_en-US.docx next to source)")
    args = ap.parse_args(argv)

    if not os.path.exists(args.source):
        print("ERROR: source file not found: %s" % args.source, file=sys.stderr)
        return 2
    try:
        pairs = load_pairs(args.pairs)
        data = build_docx(args.source, pairs, args.lang)
    except Exception as exc:
        print("ERROR: build failed: %s" % exc, file=sys.stderr)
        return 1

    out = args.output or os.path.join(
        os.path.dirname(os.path.abspath(args.source)),
        os.path.splitext(os.path.basename(args.source))[0] + "_en-US.docx",
    )
    with open(out, "wb") as f:
        f.write(data)
    print("OK: %d pairs -> %s (%d bytes)" % (len(pairs), out, len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
