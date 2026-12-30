#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bilingual DOCX / XLSX / PPTX / TXT / MD exporter.

Standalone extraction of the bilingual export algorithms from
smart-doc-platform's ``api/translation.py``. Zero platform dependency: no
FastAPI, SQLAlchemy, DB, or AI client. Translation is NOT done here -- the
caller (e.g. an LLM step in Dify) supplies paragraph-level source/target pairs;
this script surgically stacks the translation next to each original while
preserving the source file's formatting, structure, headers/footers, images and
list numbering, exactly like the original platform.

Input
-----
  source   : path to a .docx / .xlsx(.xlsm/.xltx/.xltm) / .pptx / .txt / .md file
  pairs    : JSON file (or inline JSON string) = [{"source": "...", "target": "..."}, ...]
             This is what the platform stores in ``TranslationDoc.bilingual_pairs``.
  order    : "source" (default, original first) or "target" (translation first)
  out      : output file path (optional; auto-named if omitted)

Output
------
  A bilingual file. Auto-name: <stem>_原文-译文<ext>  (order=source)
                              <stem>_译文-原文<ext>  (order=target)

Usage
-----
  python bilingual_export.py source.docx pairs.json --order source -o out.docx
  python bilingual_export.py source.xlsx '[{"source":"产品概述","target":"Product overview"}]'
  python bilingual_export.py source.pptx pairs.json --order target --lang en -o out.pptx

Dify integration
----------------
Use this as a code node after the LLM step:
  - LLM produces a JSON array of {"source","target"} pairs (pure translation).
  - This script takes the uploaded original file + that JSON and emits the
    bilingual document. Keep the LLM prompt in "pure translation" mode; bilingual
    layout is entirely deterministic here.

Dependencies (same as the original platform):
  pip install python-docx openpyxl lxml
  python-pptx is NOT required (pptx is rewritten at the XML/zip level).
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

try:
    import lxml.etree as ET_LXML
except ImportError:  # pptx path needs lxml for faithful serialization
    ET_LXML = None

_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_PPTX_BILINGUAL_NAMESPACE = "http://schemas.openxmlformats.org/drawingml/2006/main"
_DOCX_HEADER_FOOTER_PART_RE = re.compile(r"/word/(document|header\d*|footer\d*)\.xml$")

_DOCX_CONTROL_CHARS = str.maketrans({c: " " for c in "\t\n\r\v\f\x0b"})
_CHINESE_NUMBERING_FORMATS = {
    "chineseCounting", "chineseCountingThousand", "chineseLegalSimplified",
    "ideographDigital", "ideographTraditional", "japaneseCounting",
    "taiwaneseCounting", "taiwaneseCountingThousand",
}
_NUMBERING_PUNCTUATION_MAP = str.maketrans({
    "、": ".", "。": ".", "．": ".", "，": ",", "：": ":", "；": ";",
    "（": "(", "）": ")", "【": "[", "】": "]", "《": '"', "》": '"',
    "“": '"', "”": '"', "‘": "'", "’": "'",
})
_PAGE_NUMBER_ONLY_RE = re.compile(r"^[\s\dIVXLCDMivxlcdm\-./]*$")


# ---------------------------------------------------------------------------
# shared helpers (verbatim behaviour from translation.py)
# ---------------------------------------------------------------------------
def normalize_order(order: str) -> str:
    n = str(order or "").strip().lower()
    return "target" if n in {"target", "target-first", "target_first", "target-source", "target_source"} else "source"


def lookup_key(text) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def normalize_docx_text(text) -> str:
    return " ".join(str(text or "").translate(_DOCX_CONTROL_CHARS).split())


def build_translation_map(pairs) -> dict:
    """Map exact source text -> target text, skipping empty/identical pairs."""
    result = {}
    for item in pairs or []:
        if not isinstance(item, dict):
            continue
        s = str(item.get("source") or "").strip()
        t = str(item.get("target") or "").strip()
        if s and t and s not in result:
            result[s] = t
    return result


def make_lookup(tmap: dict):
    """Return a lookup that matches exact text first, then whitespace-free."""
    compact = {}
    for original, translated in tmap.items():
        if str(original).strip():
            compact.setdefault(lookup_key(original), translated)

    def lookup(text):
        t = tmap.get(text)
        if t:
            return t
        return compact.get(lookup_key(text), "")

    return lookup


def auto_output_name(source_path: str, order: str) -> str:
    base = os.path.basename(str(source_path or ""))
    stem, ext = os.path.splitext(base)
    ext = ext or ".docx"
    suffix = "_译文-原文" if normalize_order(order) == "target" else "_原文-译文"
    return f"{stem}{suffix}{ext}"


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------
def _docx_parts_matching(doc, part_re):
    for part in doc.part.package.parts:
        part_name = str(getattr(part, "partname", "") or "")
        if not part_re.search(part_name):
            continue
        element = getattr(part, "element", None)
        if element is not None:
            yield part_name, element


def _docx_paragraph_text_nodes(paragraph):
    """A paragraph's own w:t nodes, excluding nested text boxes."""
    nodes = []
    for node in paragraph.iter(f"{_WORD_NS}t"):
        ancestor = node.getparent()
        nested = False
        while ancestor is not None and ancestor is not paragraph:
            if ancestor.tag == f"{_WORD_NS}txbxContent":
                nested = True
                break
            ancestor = ancestor.getparent()
        if not nested:
            nodes.append(node)
    return nodes


def _docx_bilingual_text_entries(doc):
    """(paragraph, text_nodes, text) for body/tables/textboxes/headers/footers."""
    entries, seen = [], set()
    for _part, element in _docx_parts_matching(doc, _DOCX_HEADER_FOOTER_PART_RE):
        for para in element.iter(f"{_WORD_NS}p"):
            key = id(para)
            if key in seen:
                continue
            nodes = _docx_paragraph_text_nodes(para)
            if not nodes:
                continue
            text = "".join(n.text or "" for n in nodes)
            if not text.strip():
                continue
            if _PAGE_NUMBER_ONLY_RE.fullmatch(text.strip()):
                continue
            seen.add(key)
            entries.append((para, nodes, text))
    return entries


def _remove_tab_stops(paragraph):
    for node in list(paragraph.iter(f"{_WORD_NS}tab")):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)


def _set_t_text(node, value):
    """Set w:t text, preserving leading/trailing whitespace in OOXML.

    Without xml:space="preserve", Word strips whitespace at run boundaries,
    which glues adjacent words together (e.g. "Revision " + "History" ->
    "RevisionHistory").
    """
    node.text = value
    if value and (value[0].isspace() or value[-1].isspace()):
        node.set(_XML_SPACE, "preserve")
    elif _XML_SPACE in node.attrib:
        del node.attrib[_XML_SPACE]


def _apply_text_to_nodes(nodes, translated):
    if not nodes:
        return
    text = normalize_docx_text(translated)
    if not text:
        for node in nodes:
            _set_t_text(node, "")
        return
    weights = [len(node.text or "") for node in nodes]
    total = sum(weights)
    if total <= 0:
        weights = [1] * len(nodes)
    per = [max(1, int(len(text) * w / total)) for w in weights]
    assigned, pos = 0, 0
    for idx, node in enumerate(nodes):
        if idx == len(nodes) - 1:
            chunk = text[pos:]
        else:
            want = per[idx]
            chunk = text[pos:pos + want]
            if pos + want < len(text) and not chunk.endswith(" "):
                space = text.find(" ", pos + want)
                if 0 <= space <= pos + want + 8:
                    chunk = text[pos:space + 1]
        _set_t_text(node, chunk)
        pos += len(chunk)
        assigned += len(chunk)
    if pos < len(text):
        _set_t_text(nodes[-1], (nodes[-1].text or "") + text[pos:])


_PPR_ORDER = {
    "pStyle": 0, "keepNext": 1, "keepLines": 2, "pageBreakBefore": 3,
    "framePr": 4, "widowControl": 5, "numPr": 6, "suppressLineNumbers": 7,
    "pBdr": 8, "shd": 9, "tabs": 10, "spacing": 11, "ind": 12,
    "jc": 13, "outlineLvl": 14, "rPr": 15, "sectPr": 16, "pPrChange": 17,
}


def _ensure_pPr(paragraph):
    pPr = paragraph.find(f"{_WORD_NS}pPr")
    if pPr is None:
        pPr = paragraph.makeelement(f"{_WORD_NS}pPr", {})
        paragraph.insert(0, pPr)
    return pPr


def _insert_pPr_child(pPr, child):
    """Insert a pPr child respecting the OOXML CT_PPr element order."""
    rank = _PPR_ORDER.get(child.tag.split("}")[-1], 99)
    for idx, existing in enumerate(pPr):
        erank = _PPR_ORDER.get(existing.tag.split("}")[-1], 99)
        if erank > rank:
            pPr.insert(idx, child)
            return
    pPr.append(child)


def _disable_numbering(paragraph):
    """Explicitly disable list numbering (including numbering inherited from styles).

    Removing only a paragraph-level w:numPr is not enough: many DOCX templates
    put w:numPr inside the paragraph style (e.g. heading 2 defines "1.1", a
    step style defines "1)"). Without an explicit w:numId="0" override, the
    cloned translation paragraph is auto-numbered too, doubling every section
    and step number in the bilingual document.
    """
    pPr = _ensure_pPr(paragraph)
    old = pPr.find(f"{_WORD_NS}numPr")
    if old is not None:
        pPr.remove(old)
    numPr = pPr.makeelement(f"{_WORD_NS}numPr", {})
    ilvl = numPr.makeelement(f"{_WORD_NS}ilvl", {f"{_WORD_NS}val": "0"})
    numId = numPr.makeelement(f"{_WORD_NS}numId", {f"{_WORD_NS}val": "0"})
    numPr.append(ilvl)
    numPr.append(numId)
    _insert_pPr_child(pPr, numPr)


def _disable_page_break_before(paragraph):
    """Explicitly turn off pageBreakBefore on a cloned translation paragraph.

    Source heading styles often carry w:pageBreakBefore. When the translation is
    cloned right after the original paragraph, the same style would force the
    translation onto another page, leaving the original heading alone on a page
    with the rest blank. A direct w:pageBreakBefore w:val="0" overrides the style
    while keeping the original paragraph's page break intact.
    """
    pPr = _ensure_pPr(paragraph)
    for node in list(pPr.iter(f"{_WORD_NS}pageBreakBefore")):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)
    pbb = pPr.makeelement(f"{_WORD_NS}pageBreakBefore", {f"{_WORD_NS}val": "0"})
    _insert_pPr_child(pPr, pbb)


def _strip_fields(paragraph):
    for tag in (f"{_WORD_NS}fldChar", f"{_WORD_NS}instrText"):
        for node in list(paragraph.iter(tag)):
            run = node.getparent()
            if run is None:
                continue
            owner = run.getparent()
            if owner is not None:
                owner.remove(run)


def _localize_numbering(document, target_lang: str):
    if str(target_lang or "").lower().startswith("zh"):
        return
    for _part, element in _docx_parts_matching(document, re.compile(r"/word/numbering\.xml$")):
        for num_fmt in element.iter(f"{_WORD_NS}numFmt"):
            if num_fmt.get(f"{_WORD_NS}val") in _CHINESE_NUMBERING_FORMATS:
                num_fmt.set(f"{_WORD_NS}val", "upperRoman")
        for lvl in element.iter(f"{_WORD_NS}lvlText"):
            value = lvl.get(f"{_WORD_NS}val")
            if not value:
                continue
            localized = re.sub(r"[ \t]+", " ", value.translate(_NUMBERING_PUNCTUATION_MAP)).strip()
            if localized != value:
                lvl.set(f"{_WORD_NS}val", localized)


def _effective_numbering(paragraph, styles_xml=None, style_num_map=None):
    """Return (numId, ilvl) effective on a paragraph, or None if unnumbered."""
    pPr = paragraph.find(f"{_WORD_NS}pPr")
    sid = ""
    direct = None
    if pPr is not None:
        st = pPr.find(f"{_WORD_NS}pStyle")
        sid = st.get(f"{_WORD_NS}val") if st is not None else ""
        np = pPr.find(f"{_WORD_NS}numPr")
        if np is not None:
            nid = np.find(f"{_WORD_NS}numId")
            il = np.find(f"{_WORD_NS}ilvl")
            direct = (nid.get(f"{_WORD_NS}val") if nid is not None else None,
                      il.get(f"{_WORD_NS}val") if il is not None else None)
    if direct is not None and direct[0] == "0":
        return None  # explicit disable
    if direct is not None and direct[0] not in (None, "0"):
        return (direct[0], direct[1] or "0")
    if style_num_map is not None:
        return style_num_map.get(sid)
    return None


def _materialize_shared_numbering(document):
    """Freeze auto-numbering of lists whose numIds share one abstractNumId.

    Word treats multiple w:num instances referencing the same w:abstractNum as
    one shared counter chain (e.g. an empty numbered paragraph "2" followed by
    "2.1", "2.2" under the same abstract). Some DOCX renderers / editors treat
    them as independent lists, rendering "1" + "1.8" instead. To keep numbering
    identical across Word and editors, materialize the computed number as literal
    text on the original paragraphs and disable their auto-numbering, and strip
    the numbering from styles that reference the shared numbered abstract.
    """
    num_part = None
    style_part = None
    for _part, element in _docx_parts_matching(document, re.compile(r"/word/numbering\.xml$")):
        num_part = element
    for _part, element in _docx_parts_matching(document, re.compile(r"/word/styles\.xml$")):
        style_part = element
    if num_part is None or style_part is None:
        return

    abstract_by_num = {}
    for n in num_part.findall(f"{_WORD_NS}num"):
        aid = n.find(f"{_WORD_NS}abstractNumId")
        if aid is not None:
            abstract_by_num[n.get(f"{_WORD_NS}numId")] = aid.get(f"{_WORD_NS}val")
    abstract_defs = {a.get(f"{_WORD_NS}abstractNumId"): a for a in num_part.findall(f"{_WORD_NS}abstractNum")}

    num_ids_by_abstract = {}
    for nid, aid in abstract_by_num.items():
        num_ids_by_abstract.setdefault(aid, []).append(nid)

    # Only numbered shared abstracts (not bullets) need materialization
    shared_abstracts = set()
    for aid, nids in num_ids_by_abstract.items():
        if len(nids) < 2:
            continue
        a = abstract_defs.get(aid)
        if a is None:
            continue
        if any("%" in (lvl.find(f"{_WORD_NS}lvlText").get(f"{_WORD_NS}val") or "")
               for lvl in a.findall(f"{_WORD_NS}lvl")
               if lvl.find(f"{_WORD_NS}lvlText") is not None):
            shared_abstracts.add(aid)
    if not shared_abstracts:
        return

    style_num_map = {}
    for st in style_part.findall(f"{_WORD_NS}style"):
        sp = st.find(f"{_WORD_NS}pPr")
        if sp is None:
            continue
        np = sp.find(f"{_WORD_NS}numPr")
        if np is None:
            continue
        nid = np.find(f"{_WORD_NS}numId")
        il = np.find(f"{_WORD_NS}ilvl")
        if nid is not None:
            style_num_map[st.get(f"{_WORD_NS}styleId")] = (nid.get(f"{_WORD_NS}val"),
                                                           il.get(f"{_WORD_NS}val") if il is not None else "0")

    counters = {aid: {} for aid in shared_abstracts}
    for _part, element in _docx_parts_matching(document, re.compile(r"/word/(document|header\d*|footer\d*)\.xml$")):
        for para in element.iter(f"{_WORD_NS}p"):
            eff = _effective_numbering(para, style_num_map=style_num_map)
            if eff is None:
                continue
            nid, ilvl = eff
            aid = abstract_by_num.get(nid)
            if aid not in shared_abstracts:
                continue
            a = abstract_defs[aid]
            lvl = a.find(f"{_WORD_NS}lvl[@{_WORD_NS}ilvl='{ilvl}']")
            if lvl is None:
                continue
            lvl_text_el = lvl.find(f"{_WORD_NS}lvlText")
            if lvl_text_el is None:
                continue
            lvl_text = lvl_text_el.get(f"{_WORD_NS}val") or ""
            start_el = lvl.find(f"{_WORD_NS}start")
            start = int(start_el.get(f"{_WORD_NS}val")) if start_el is not None else 1

            c = counters[aid]
            depth = int(ilvl)
            # In Word's shared-counter model for this abstract, level 0 already
            # has the implicit Chapter 1 value, so the first explicit level-0
            # marker renders 2 (Chapter 2); deeper levels start at 1.
            c[depth] = c.get(depth, start if depth == 0 else start - 1) + 1
            for deeper in list(c):
                if deeper > depth:
                    del c[deeper]
            rendered = lvl_text
            for k in range(9, 0, -1):
                rendered = rendered.replace(f"%{k}", str(c.get(k - 1, 1)))
            suff_el = lvl.find(f"{_WORD_NS}suff")
            suff = suff_el.get(f"{_WORD_NS}val") if suff_el is not None else "space"
            suffix = " " if suff == "space" else ("\t" if suff == "tab" else "")
            prefix = rendered + suffix

            nodes = _docx_paragraph_text_nodes(para)
            if nodes:
                _set_t_text(nodes[0], prefix + (nodes[0].text or ""))
            else:
                # Empty numbered paragraph (e.g. the standalone "2" / "3" chapter
                # marker): insert a literal run carrying the computed number.
                # If the source paragraph marks its numbering hidden (w:vanish in
                # pPr/rPr), hide the literal run too so PDF/print output matches
                # the original (the number still exists as a counter anchor).
                run = para.makeelement(f"{_WORD_NS}r", {})
                pPr = para.find(f"{_WORD_NS}pPr")
                p_rPr = pPr.find(f"{_WORD_NS}rPr") if pPr is not None else None
                if p_rPr is not None and p_rPr.find(f"{_WORD_NS}vanish") is not None:
                    rPr = run.makeelement(f"{_WORD_NS}rPr", {})
                    rPr.append(rPr.makeelement(f"{_WORD_NS}vanish", {}))
                    run.append(rPr)
                t = run.makeelement(f"{_WORD_NS}t", {})
                _set_t_text(t, prefix.rstrip())
                run.append(t)
                para.append(run)
            _disable_numbering(para)

    # Remove numbering from styles referencing shared numbered abstracts so
    # editors that strip direct numPr overrides cannot re-number these paragraphs.
    for st in style_part.findall(f"{_WORD_NS}style"):
        sp = st.find(f"{_WORD_NS}pPr")
        if sp is None:
            continue
        np = sp.find(f"{_WORD_NS}numPr")
        if np is None:
            continue
        nid = np.find(f"{_WORD_NS}numId")
        if nid is not None and abstract_by_num.get(nid.get(f"{_WORD_NS}val")) in shared_abstracts:
            sp.remove(np)


def build_docx(source_path, pairs, order="source", target_lang=""):
    from docx import Document
    from title_case import apply_fixed_terms, is_title_paragraph, style_name_map, to_sentence_case

    document = Document(source_path)
    lookup = make_lookup(build_translation_map(pairs))
    style_names = style_name_map(document)
    first_is_source = normalize_order(order) == "source"
    for para, _nodes, text in _docx_bilingual_text_entries(document):
        translated = str(lookup(text) or "").strip()
        if not translated or translated == text:
            continue
        translated = apply_fixed_terms(translated, text)
        if is_title_paragraph(para, style_names, text):
            translated = to_sentence_case(translated, text)
        clone = copy.deepcopy(para)
        _strip_fields(clone)
        for tag in (f"{_WORD_NS}drawing", f"{_WORD_NS}pict", f"{_WORD_NS}object"):
            for el in list(clone.iter(tag)):
                parent = el.getparent()
                if parent is not None:
                    parent.remove(el)
        _remove_tab_stops(clone)
        _disable_page_break_before(clone)
        _apply_text_to_nodes(_docx_paragraph_text_nodes(clone), translated)
        if first_is_source:
            _disable_numbering(clone)
            para.addnext(clone)
        else:
            _disable_numbering(para)
            para.addprevious(clone)
    _materialize_shared_numbering(document)
    _localize_numbering(document, target_lang)
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# XLSX
# ---------------------------------------------------------------------------
def build_xlsx(source_path, pairs, order="source"):
    from openpyxl import load_workbook

    try:
        wb = load_workbook(source_path)
    except TypeError as exc:
        if "InlineFont" not in str(exc) or "name" not in str(exc):
            raise
        repaired = io.BytesIO()
        with zipfile.ZipFile(source_path) as zin, zipfile.ZipFile(repaired, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                raw = zin.read(info.filename)
                if info.filename.endswith(".xml"):
                    raw = re.sub(rb'<rFont[^>]*name="[^"]*"[^>]*/>', b'', raw)
                zout.writestr(info, raw)
        repaired.seek(0)
        wb = load_workbook(repaired)

    first_is_source = normalize_order(order) == "source"
    lookup = make_lookup(build_translation_map(pairs))

    for ws in wb.worksheets:
        for hf_name in ["oddHeader", "oddFooter", "evenHeader", "evenFooter", "firstHeader", "firstFooter"]:
            hf = getattr(ws, hf_name, None)
            if not hf:
                continue
            for part_name in ["left", "center", "right"]:
                part = getattr(hf, part_name, None)
                text = str(getattr(part, "text", "") or "").strip()
                if not text:
                    continue
                translated = str(lookup(text) or "").strip()
                if not translated or translated == text:
                    continue
                a, b = (text, translated) if first_is_source else (translated, text)
                part.text = f"{a}\n{b}"
        for row in ws.iter_rows():
            for cell in row:
                value = cell.value
                if not isinstance(value, str) or not value.strip():
                    continue
                text = value.strip()
                translated = str(lookup(text) or "").strip()
                if not translated or translated == text:
                    continue
                a, b = (text, translated) if first_is_source else (translated, text)
                cell.value = f"{a}\n{b}"
                alignment = copy.copy(cell.alignment)
                alignment.wrap_text = True
                cell.alignment = alignment

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# PPTX (XML/zip level -- preserves all formatting and positions)
# ---------------------------------------------------------------------------
def _pptx_translatable_part(name: str) -> bool:
    return (
        name.startswith("ppt/slides/slide")
        or name.startswith("ppt/notesSlides/notesSlide")
        or name.startswith("ppt/slideMasters/slideMaster")
        or name.startswith("ppt/slideLayouts/slideLayout")
        or name.startswith("ppt/notesMasters/notesMaster")
        or name.startswith("ppt/handoutMasters/handoutMaster")
    )


def build_pptx(source_path, pairs, order="source"):
    if ET_LXML is None:
        raise RuntimeError("PPTX bilingual export requires lxml: pip install lxml")
    first_is_source = normalize_order(order) == "source"
    ns = f"{{{_PPTX_BILINGUAL_NAMESPACE}}}"
    t_tag, p_tag = f"{ns}t", f"{ns}p"

    lookup = {}
    for original, translated in build_translation_map(pairs).items():
        lookup[lookup_key(original)] = translated
    if not lookup:
        with open(source_path, "rb") as f:
            return f.read()

    with zipfile.ZipFile(source_path, "r") as zin:
        entries = [(zinfo, zin.read(zinfo)) for zinfo in zin.infolist()]

    rewritten = {}
    for zinfo, raw in entries:
        name = zinfo.filename
        if not name.endswith(".xml") or "/_rels/" in name or not _pptx_translatable_part(name):
            continue
        try:
            root = ET_LXML.fromstring(raw)
        except Exception:
            continue
        changed = False
        for paragraph in list(root.iter(p_tag)):
            nodes = [n for n in paragraph.iter(t_tag)]
            if not nodes:
                continue
            source_text = "".join(n.text or "" for n in nodes)
            translated = lookup.get(lookup_key(source_text))
            if not translated:
                matches = [lookup.get(lookup_key(n.text or "")) for n in nodes]
                if not any(matches):
                    continue
                translated = "".join(m or (n.text or "") for n, m in zip(nodes, matches))
            clone = copy.deepcopy(paragraph)
            cnodes = [n for n in clone.iter(t_tag)]
            if not cnodes:
                continue
            cnodes[0].text = translated
            for n in cnodes[1:]:
                n.text = ""
            parent = paragraph.getparent()
            if parent is None:
                continue
            pos = parent.index(paragraph)
            parent.insert(pos if not first_is_source else pos + 1, clone)
            changed = True
        if changed:
            rewritten[name] = ET_LXML.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=False)

    if not rewritten:
        with open(source_path, "rb") as f:
            return f.read()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for zinfo, raw in entries:
            zout.writestr(copy.copy(zinfo), rewritten.get(zinfo.filename, raw))
    return buf.getvalue()


def build_text(source_path, pairs, order="source"):
    """Build bilingual .txt / .md by interleaving each translated line next to its original.

    Preserves blank lines and Markdown line-leading markers (#, >, -, 1.) so the
    bilingual .md remains valid Markdown. Output uses UTF-8 with LF endings.
    """
    with open(source_path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ends_with_newline = raw.endswith(("\n", "\r"))
    if ends_with_newline and lines and lines[-1] == "":
        lines.pop()

    lookup = make_lookup(build_translation_map(pairs))
    first_is_source = normalize_order(order) == "source"
    prefix_re = re.compile(r"^(\s*(?:#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)?)")
    out = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            out.append("")
            continue
        translated = str(lookup(stripped) or "").strip()
        if not translated or translated == stripped:
            out.append(line)
            continue
        prefix = prefix_re.match(line).group(1)
        bilingual_line = prefix + translated
        if first_is_source:
            out.extend([line, bilingual_line])
        else:
            out.extend([bilingual_line, line])
    text = "\n".join(out)
    if ends_with_newline:
        text += "\n"
    return text.encode("utf-8")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def load_pairs(arg: str):
    if os.path.exists(arg):
        with open(arg, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = json.loads(arg)
    if isinstance(data, dict) and "pairs" in data:
        data = data["pairs"]
    if not isinstance(data, list):
        raise ValueError("pairs must be a JSON array of {source, target}")
    return data


def main(argv=None):
    p = argparse.ArgumentParser(description="Build bilingual DOCX/XLSX/PPTX/TXT/MD from source file + translation pairs.")
    p.add_argument("source", help="source .docx/.xlsx/.xlsm/.xltx/.xltm/.pptx/.txt/.md file")
    p.add_argument("pairs", help="JSON file or inline JSON: [{\"source\":\"...\",\"target\":\"...\"}]")
    p.add_argument("--order", default="source", choices=["source", "target"], help="which line comes first (default: source)")
    p.add_argument("--lang", default="", help="target language code, e.g. en (used for DOCX numbering localization)")
    p.add_argument("-o", "--output", default="", help="output path (default: auto-named next to source)")
    args = p.parse_args(argv)

    source = args.source
    if not os.path.exists(source):
        print(f"ERROR: source file not found: {source}", file=sys.stderr)
        return 2
    ext = os.path.splitext(source)[1].lower()
    pairs = load_pairs(args.pairs)
    out = args.output or os.path.join(os.path.dirname(os.path.abspath(source)), auto_output_name(source, args.order))

    try:
        if ext == ".docx":
            data = build_docx(source, pairs, args.order, args.lang)
        elif ext in {".xlsx", ".xlsm", ".xltx", ".xltm"}:
            data = build_xlsx(source, pairs, args.order)
        elif ext == ".pptx":
            data = build_pptx(source, pairs, args.order)
        elif ext in {".txt", ".md"}:
            data = build_text(source, pairs, args.order)
        else:
            print(f"ERROR: unsupported format: {ext} (supported: docx/xlsx/xlsm/xltx/xltm/pptx/txt/md)", file=sys.stderr)
            return 2
    except Exception as exc:
        print(f"ERROR: build failed: {exc}", file=sys.stderr)
        return 1

    with open(out, "wb") as f:
        f.write(data)
    print(f"OK: {len(pairs)} pairs -> {out} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
