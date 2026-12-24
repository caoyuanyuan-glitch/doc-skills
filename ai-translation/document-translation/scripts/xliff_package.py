#!/usr/bin/env python3
"""
xliff_package.py - Standalone XLIFF (1.2 / 2.0) translation service.

Ported from smart-doc-platform's ``01_SOURCE/api/translation.py`` XLIFF handlers
into a pure, dependency-light module driven by a translation callback. No
FastAPI / DB / AI client dependency: pass in any ``translate(text) -> str``
(e.g. one that calls the Dify MCP).

Capabilities:
- Parse XLIFF 1.2 / 2.0, namespaced or unqualified (PTC megalink style).
- Extract translatable <source> text (existing <target> excluded).
- Translate segment-by-segment, preserving inline markup via positional tokens
  ([[T0]]..[[/T0]] / [[S0]]), with an in-place fallback if tokens get mangled.
- Write back <target state="translated">; never overwrite an existing non-empty
  target (idempotent / preserves human output).
- Preserve DOCTYPE, XML declaration, namespaces, and inline tag positions.
- Zip packages: translate every .xlf/.xliff member while keeping layout.

Public API:
    detect_namespace(root) -> str
    collect_sources(xlf_bytes: bytes) -> List[str]
    apply_translations(xlf_bytes: bytes, translate) -> (bytes, originals, translated)
    translate_file(path, translate, out_path=None) -> bytes
    collect_package_sources(package_bytes: bytes) -> List[str]
    apply_package_translations(package_bytes, translate) -> (bytes, dict)
    verify_package(source_bytes, output_bytes) -> (bool, list)
    finalize(package_bytes, translate, source_bytes=None, verify=True) -> dict

    ``finalize`` accepts either a standalone XLF (bytes starting with XML/XLIFF)
    or a zip package. It detects automatically.
"""

from __future__ import annotations

import io
import re
import zipfile
from copy import deepcopy
from typing import Callable, List, Optional, Tuple

try:
    from lxml import etree as ET
    _HAS_LXML = True
except Exception:  # pragma: no cover - fallback to stdlib
    import xml.etree.ElementTree as ET
    _HAS_LXML = False


XLIFF_NAMESPACE_12 = "urn:oasis:names:tc:xliff:document:1.2"
XLIFF_NAMESPACE_20 = "urn:oasis:names:tc:xliff:document:2.0"
XLIFF_NAMESPACES = (XLIFF_NAMESPACE_12, XLIFF_NAMESPACE_20)
XLIFF_EXTENSIONS = (".xlf", ".xliff")

# Inline tags that carry no translatable prose themselves (their tails do).
XLIFF_PLACEHOLDER_TAGS = {"ph", "bpt", "ept", "it", "x", "sc", "ec", "sm", "em", "pc"}
# Inline markup whose enclosed text is still prose and must be translated.
XLIFF_INLINE_ELEMENTS = {"g", "mrk", "sub", "sup", "bpt", "ept", "it"}

_SEGMENT_TOKEN_RE = re.compile(r"\[\[\s*(/?)\s*([TS])\s*(\d+)\s*\]\]")


# --------------------------------------------------------------------------- #
# XML helpers
# --------------------------------------------------------------------------- #
def _local_name(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def _strip_segment_tokens(text: str) -> str:
    return _SEGMENT_TOKEN_RE.sub("", text or "").strip()


def _segment_has_text(text: str) -> bool:
    return bool(_strip_segment_tokens(text))


def _shallow_clone(node):
    try:
        return node.makeelement(node.tag, dict(node.attrib), nsmap=node.nsmap)
    except Exception:
        return node.makeelement(node.tag, dict(node.attrib))


def _clone_without_tail(node):
    clone = deepcopy(node)
    clone.tail = None
    return clone


def _flatten_inline_node(node, parts, tokens, counter, inline_tags, opaque_tags, all_other_inline):
    if node.text:
        parts.append(node.text)
    for child in list(node):
        name = _local_name(child.tag)
        index = counter[0]
        counter[0] += 1
        tokens[index] = child
        is_inline = all_other_inline or name in inline_tags
        if name in opaque_tags or not is_inline or not "".join(child.itertext()).strip():
            parts.append(f"[[S{index}]]")
        else:
            parts.append(f"[[T{index}]]")
            _flatten_inline_node(child, parts, tokens, counter, inline_tags, opaque_tags, all_other_inline)
            parts.append(f"[[/T{index}]]")
        if child.tail:
            parts.append(child.tail)


def _apply_translated_segment(element, translated, tokens):
    container = element.makeelement("__segment__", {})
    stack = [container]
    used = set()

    def _append_text(raw):
        if not raw:
            return
        current = stack[-1]
        if len(current):
            last = current[-1]
            last.tail = (last.tail or "") + raw
        else:
            current.text = (current.text or "") + raw

    cursor = 0
    for match in _SEGMENT_TOKEN_RE.finditer(translated):
        _append_text(translated[cursor:match.start()])
        cursor = match.end()
        closing, kind, raw_index = match.group(1), match.group(2), int(match.group(3))
        node = tokens.get(raw_index)
        if node is None:
            continue
        if kind == "S":
            if raw_index in used:
                continue
            used.add(raw_index)
            stack[-1].append(_clone_without_tail(node))
            continue
        if closing:
            if len(stack) > 1:
                stack.pop()
            continue
        if raw_index in used:
            continue
        used.add(raw_index)
        rebuilt = _shallow_clone(node)
        stack[-1].append(rebuilt)
        stack.append(rebuilt)
    _append_text(translated[cursor:])

    for index, node in tokens.items():
        if index not in used:
            stack[-1].append(_clone_without_tail(node))

    element.text = container.text
    for child in list(element):
        element.remove(child)
    for child in list(container):
        element.append(child)


def _segment_tokens_balanced(translated: str, tokens) -> bool:
    if not tokens:
        return True
    opened = set()
    depth = 0
    for match in _SEGMENT_TOKEN_RE.finditer(translated or ""):
        closing, kind, raw_index = match.group(1), match.group(2), int(match.group(3))
        if raw_index not in tokens:
            return False
        if kind == "S":
            if raw_index in opened:
                return False
            opened.add(raw_index)
            continue
        if closing:
            if depth == 0:
                return False
            depth -= 1
        else:
            if raw_index in opened:
                return False
            depth += 1
            opened.add(raw_index)
    return depth == 0 and opened == set(tokens)


def _translate_in_place(node, translate, inline_tags, opaque_tags, all_other_inline, originals, translated):
    def _tt(raw):
        stripped = raw.strip()
        if not stripped:
            return raw
        out = translate(stripped)
        if not out or not out.strip():
            return raw
        originals.append(stripped)
        translated.append(out)
        return raw.replace(stripped, out, 1)

    if _local_name(node.tag) in opaque_tags:
        if node.tail:
            node.tail = _tt(node.tail)
        return
    if node.text:
        node.text = _tt(node.text)
    for child in list(node):
        _translate_in_place(child, translate, inline_tags, opaque_tags, all_other_inline, originals, translated)
    if node.tail:
        node.tail = _tt(node.tail)


def _translate_structured_content(element, translate, inline_tags, opaque_tags, all_other_inline, originals, translated):
    for child in list(element):
        name = _local_name(child.tag)
        if name in opaque_tags:
            continue
        if all_other_inline or name in inline_tags:
            continue
        _translate_structured_content(child, translate, inline_tags, opaque_tags, all_other_inline, originals, translated)

    parts = []
    tokens = {}
    counter = [0]
    if element.text:
        parts.append(element.text)
    for child in list(element):
        name = _local_name(child.tag)
        index = counter[0]
        counter[0] += 1
        tokens[index] = child
        is_inline = all_other_inline or name in inline_tags
        if name in opaque_tags or not is_inline or not "".join(child.itertext()).strip():
            parts.append(f"[[S{index}]]")
        else:
            parts.append(f"[[T{index}]]")
            _flatten_inline_node(child, parts, tokens, counter, inline_tags, opaque_tags, all_other_inline)
            parts.append(f"[[/T{index}]]")
        if child.tail:
            parts.append(child.tail)

    template = "".join(parts)
    if not _segment_has_text(template):
        return
    out = translate(template)
    if not out or not out.strip():
        return
    if not _segment_tokens_balanced(out, tokens):
        _translate_in_place(element, translate, inline_tags, opaque_tags, all_other_inline, originals, translated)
        return
    originals.append(_strip_segment_tokens(template))
    translated.append(_strip_segment_tokens(out))
    _apply_translated_segment(element, out, tokens)


# --------------------------------------------------------------------------- #
# Namespace / segment discovery
# --------------------------------------------------------------------------- #
def detect_namespace(root) -> str:
    tag = getattr(root, "tag", "")
    if isinstance(tag, str) and tag.startswith("{"):
        ns = tag[1:].split("}", 1)[0]
        if ns in XLIFF_NAMESPACES:
            return ns
        raise ValueError("无法识别 XLIFF 命名空间: %s" % ns)
    if isinstance(tag, str) and _local_name(tag) == "xliff":
        # Some tools (e.g. PTC megalink) emit XLIFF without xmlns.
        return ""
    version = str(root.get("version") or "").strip()
    return XLIFF_NAMESPACE_20 if version.startswith("2") else XLIFF_NAMESPACE_12


def _tag(ns: str, name: str) -> str:
    return "{%s}%s" % (ns, name) if ns else name


def _is_20(root, ns: str) -> bool:
    if ns == XLIFF_NAMESPACE_20:
        return True
    if ns == XLIFF_NAMESPACE_12:
        return False
    return str(root.get("version") or "").strip().startswith("2")


def _segment_pairs(root):
    ns = detect_namespace(root)
    pairs = []
    if _is_20(root, ns):
        for segment in root.iter(_tag(ns, "segment")):
            src = segment.find(_tag(ns, "source"))
            if src is not None:
                pairs.append((segment, src))
    else:
        for unit in root.iter(_tag(ns, "trans-unit")):
            src = unit.find(_tag(ns, "source"))
            if src is not None:
                pairs.append((unit, src))
    return pairs, ns


def collect_sources(xlf_bytes: bytes) -> List[str]:
    """Return all translatable <source> texts (existing <target> excluded)."""
    parser = ET.XMLParser(remove_blank_text=False, strip_cdata=False) if _HAS_LXML else None
    root = ET.fromstring(xlf_bytes, parser=parser) if parser else ET.fromstring(xlf_bytes)
    pairs, ns = _segment_pairs(root)
    out = []
    for _container, src in pairs:
        text = "".join(src.itertext()).strip()
        if text:
            out.append(text)
    return out


# --------------------------------------------------------------------------- #
# Core translation
# --------------------------------------------------------------------------- #
def apply_translations(xlf_bytes: bytes, translate: Callable[[str], str]) -> Tuple[bytes, List[str], List[str]]:
    """Translate a single XLF document. Returns (bytes, originals, translated)."""
    if _HAS_LXML:
        parser = ET.XMLParser(remove_blank_text=False, strip_cdata=False)
        tree = ET.fromstring(xlf_bytes, parser=parser).getroottree()
        root = tree.getroot()
    else:
        root = ET.fromstring(xlf_bytes)
        tree = None

    pairs, ns = _segment_pairs(root)
    if not pairs:
        raise ValueError("未找到可翻译的 XLIFF trans-unit/segment（需 XLIFF 1.2 或 2.0）")

    originals: List[str] = []
    translated: List[str] = []

    for container, src in pairs:
        source_text = "".join(src.itertext()).strip()
        if not source_text:
            continue
        existing = container.find(_tag(ns, "target"))
        if existing is not None:
            existing_text = "".join(existing.itertext()).strip()
            if existing_text:
                # Preserve an existing human translation (idempotent).
                originals.append(source_text)
                translated.append(existing_text)
                continue

        target = src.makeelement(_tag(ns, "target"), {"state": "translated"})
        target.text = src.text
        for child in list(src):
            target.append(deepcopy(child))
        _translate_structured_content(
            target, translate, XLIFF_INLINE_ELEMENTS,
            XLIFF_PLACEHOLDER_TAGS, True, originals, translated,
        )
        if existing is not None:
            container.replace(existing, target)
        else:
            src.addnext(target)

    if not translated:
        raise ValueError("XLF 文件中没有可翻译文本")

    if _HAS_LXML:
        kwargs = dict(xml_declaration=True, encoding="UTF-8", pretty_print=False)
        doctype = tree.docinfo.doctype
        if doctype:
            kwargs["doctype"] = doctype
        out = ET.tostring(tree, **kwargs)
    else:
        out = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
    return out, originals, translated


def translate_file(path: str, translate: Callable[[str], str], out_path: Optional[str] = None) -> bytes:
    with open(path, "rb") as f:
        data = f.read()
    out, _, _ = apply_translations(data, translate)
    if out_path:
        with open(out_path, "wb") as f:
            f.write(out)
    return out


# --------------------------------------------------------------------------- #
# Zip package support (imeCMS packages containing xlf members)
# --------------------------------------------------------------------------- #
def _is_xlf_name(name: str) -> bool:
    low = name.lower()
    return low.endswith(XLIFF_EXTENSIONS) and not name.startswith("__MACOSX/") and "/." not in name


def collect_package_sources(package_bytes: bytes) -> List[str]:
    out: List[str] = []
    with zipfile.ZipFile(io.BytesIO(package_bytes)) as z:
        for name in z.namelist():
            if not _is_xlf_name(name):
                continue
            try:
                out.extend(collect_sources(z.read(name)))
            except Exception:
                continue
    return out


def apply_package_translations(package_bytes: bytes, translate: Callable[[str], str]) -> Tuple[bytes, dict]:
    """Translate all .xlf/.xliff members inside a zip, keeping structure."""
    stats = {"members": 0, "segments": 0, "skipped": []}
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package_bytes)) as zin, \
            zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            raw = zin.read(info.filename)
            if _is_xlf_name(info.filename):
                try:
                    new_raw, originals, translated = apply_translations(raw, translate)
                    raw = new_raw
                    stats["members"] += 1
                    stats["segments"] += len(translated)
                except Exception as exc:
                    stats["skipped"].append({"member": info.filename, "error": str(exc)})
            zout.writestr(info, raw)
    return buf.getvalue(), stats


def verify_package(source_bytes: bytes, output_bytes: bytes) -> Tuple[bool, List[str]]:
    """Structural check: same member set; every XLF source has a non-empty target."""
    failures: List[str] = []
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as a, zipfile.ZipFile(io.BytesIO(output_bytes)) as b:
        na, nb = set(a.namelist()), set(b.namelist())
        if na != nb:
            failures.append("member set changed: missing=%s added=%s" % (sorted(na - nb), sorted(nb - na)))
        for name in sorted(na & nb):
            if not _is_xlf_name(name):
                continue
            try:
                root = ET.fromstring(b.read(name))
                pairs, ns = _segment_pairs(root)
                for container, src in pairs:
                    st = "".join(src.itertext()).strip()
                    if not st:
                        continue
                    tgt = container.find(_tag(ns, "target"))
                    if tgt is None or not "".join(tgt.itertext()).strip():
                        failures.append("%s: missing/empty target for %r" % (name, st[:40]))
            except Exception as exc:
                failures.append("%s: parse error %s" % (name, exc))
    return (not failures), failures


# --------------------------------------------------------------------------- #
# Unified entry point
# --------------------------------------------------------------------------- #
def _looks_like_zip(data: bytes) -> bool:
    return data[:2] == b"PK"


def finalize(package_bytes: bytes, translate: Callable[[str], str],
             source_bytes: Optional[bytes] = None, verify: bool = True) -> dict:
    """Translate a standalone XLF or a zip package; return a result dict."""
    if _looks_like_zip(package_bytes):
        out, stats = apply_package_translations(package_bytes, translate)
        result = {"kind": "package", "package": out, "stats": stats}
        if verify and source_bytes is not None:
            passed, failures = verify_package(source_bytes, out)
            result["verified"] = passed
            result["failures"] = failures
        return result

    out, originals, translated = apply_translations(package_bytes, translate)
    return {
        "kind": "xliff",
        "xlf": out,
        "originals": originals,
        "translated": translated,
        "stats": {"segments": len(translated)},
    }


if __name__ == "__main__":
    import argparse, json, sys
    ap = argparse.ArgumentParser(description="XLIFF translation helper (needs a translate callback; use as a module)")
    ap.add_argument("file", help="standalone .xlf/.xliff file")
    ap.add_argument("--collect", action="store_true", help="just print <source> texts as JSON")
    args = ap.parse_args()
    with open(args.file, "rb") as f:
        data = f.read()
    if args.collect:
        print(json.dumps(collect_sources(data), ensure_ascii=False, indent=2))
    else:
        print("Use as a module: pass translate(text)->str to apply_translations/finalize", file=sys.stderr)
