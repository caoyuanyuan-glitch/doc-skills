# -*- coding: utf-8 -*-
"""DITA / imeCMS package translation helpers (stdlib only).

Fused into smart-doc-platform from the standalone ``dita-package-translation``
skill so the DITA pipeline in ``api/translation.py`` gains the capabilities the
original lxml-based ``_translate_dita_xml`` lacked:

  1. Title-attribute translation (``navtitle``, ``cms:title``, ``productname``...)
  2. Language-field switching (``xml:lang``, ``cms:lang``, ``iba_lang``...)
     while preserving provenance fields (``sourceLang`` / ``cms:sourceLang``).
  3. XML-unsafe character escaping for agent/AI supplied translations.
  4. Master-scheme conref repair (``com.imecms.doc.XMLDocumentMaster:...`` ->
     local ``DTOxxx.dita#topic-...`` references).
  5. Structure-preserving verification (tags, binaries, conrefs, language fields).

Design notes
------------
* Pure stdlib. No FastAPI / SQLAlchemy / lxml / AI-client dependency, so it can
  be imported by ``translation.py`` or reused standalone by an MCP tool.
* Translation is NOT performed here. Callers supply ``title_map`` / ``text_map``
  (string -> translation) exactly as the toolkit's ``apply`` step consumed
  ``translations.json`` / ``title_translations.json``.
* All functions take/return bytes or in-memory dicts. No fixed workdir, no
  argparse, no print -> logging, so concurrent requests cannot collide.

Source of truth: ``07_SKILLS/dita-package-translation/scripts/dita_toolkit.py``
and ``scripts/config.default.json`` (source_commit recorded in MANIFEST.json).
"""
from __future__ import annotations

import io
import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Callable, Dict, List, Mapping, Optional, Tuple

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

_DEFAULT_CONFIG_FILENAME = "dita_package_config.json"

_DEFAULT_CONFIG: dict = {
    "source_lang": "zh-CN",
    "target_lang": "en-US",
    "cjk_pattern": "[\\u4e00-\\u9fff]",
    "text_file_extensions": [".dita", ".ditamap", ".xml", ".json"],
    "language_attributes": ["xml:lang", "lang", "cms:lang", "iba_lang", "imeCMS:iba_lang"],
    "source_language_attributes": ["sourceLang", "cms:sourceLang", "iba_sourceLang"],
    "json_language_keys": ["lang", "iba_lang", "xml:lang", "imeCMS:iba_lang"],
    "json_source_language_keys": ["sourceLang", "iba_sourceLang", "cms:sourceLang"],
    "title_attributes": {
        "*.ditamap": ["navtitle", "cms:title"],
        "infotree.xml": ["productname", "name", "cms:title", "navtitle", "title"],
        "*.dita": ["cms:title"],
    },
    "json_title_keys": ["iba_title", "name"],
    "conref_attr": "conref",
    "conref_master_scheme": "com.imecms.doc.XMLDocumentMaster",
}


def load_config(path: Optional[str] = None) -> dict:
    """Load field-mapping config. Falls back to bundled defaults when absent.

    Resolution order: explicit ``path`` -> ``DITA_PACKAGE_CONFIG`` env var ->
    ``dita_package_config.json`` next to this module -> built-in defaults.
    """
    candidate = path or os.environ.get("DITA_PACKAGE_CONFIG")
    if not candidate:
        candidate = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 _DEFAULT_CONFIG_FILENAME)
    if candidate and os.path.exists(candidate):
        with open(candidate, encoding="utf-8") as f:
            loaded = json.load(f)
        cfg = dict(_DEFAULT_CONFIG)
        cfg.update(loaded)
        return cfg
    return dict(_DEFAULT_CONFIG)


def cjk_re(cfg: Mapping):
    return re.compile(cfg.get("cjk_pattern", r"[\u4e00-\u9fff]"))


# ---------------------------------------------------------------------------
# Tokenizer / XML primitives (verbatim behaviour from the toolkit)
# ---------------------------------------------------------------------------

ATTR_RE = re.compile(r"([A-Za-z_:][\w:.-]*)(\s*=\s*)\"([^\"]*)\"")
_ENTITY_RE = re.compile(r"&(?:#\d+|#x[0-9A-Fa-f]+|[A-Za-z][\w.-]*);")


def rel_key(zip_name: str) -> str:
    return zip_name.replace("\\", "/")


def tokenize(s: str):
    """Yield ('tag', token) / ('text', token), quote-safe for '>' in attrs."""
    i, n, buf = 0, len(s), []
    while i < n:
        if s[i] == "<":
            if buf:
                yield "text", "".join(buf)
                buf = []
            j = i + 1
            quote = None
            while j < n:
                c = s[j]
                if quote:
                    if c == quote:
                        quote = None
                elif c in ('"', "'"):
                    quote = c
                elif c == ">":
                    break
                j += 1
            j = min(j + 1, n)
            yield "tag", s[i:j]
            i = j
        else:
            buf.append(s[i])
            i += 1
    if buf:
        yield "text", "".join(buf)


def xml_safe(text: str) -> str:
    """Escape bare &, <, > while preserving valid entity references."""
    placeholders: Dict[str, str] = {}

    def stash(m):
        key = "\x00ENT%d\x00" % len(placeholders)
        placeholders[key] = m.group(0)
        return key

    text = _ENTITY_RE.sub(stash, text or "")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for key, val in placeholders.items():
        text = text.replace(key, val)
    return text


def fnmatch_pattern(pattern: str, name: str) -> bool:
    if pattern == "*":
        return True
    if pattern.startswith("*."):
        return name.endswith(pattern[1:])
    return pattern == name


def matched_attr_names(cfg: Mapping, filename: str) -> set:
    names = set()
    for pattern, attrs in cfg.get("title_attributes", {}).items():
        if fnmatch_pattern(pattern, filename) or fnmatch_pattern(pattern, os.path.basename(filename)):
            names.update(attrs)
    return names


def is_text_file(name: str, cfg: Mapping) -> bool:
    return name.endswith(tuple(cfg.get("text_file_extensions", [".dita", ".ditamap", ".xml", ".json"])))


# ---------------------------------------------------------------------------
# Worklist generation (toolkit `analyze`, adapted to in-memory zip bytes)
# ---------------------------------------------------------------------------

def collect_title_values(package_bytes: bytes, cfg: Optional[Mapping] = None) -> List[str]:
    """Return unique CJK title strings (text-node + attribute + JSON keys).

    Mirrors the toolkit's ``analyze`` step so callers can build the same
    ``title_translations`` map the ``apply`` step expects.
    """
    cfg = cfg or load_config()
    cjk = cjk_re(cfg)
    values: Counter = Counter()
    with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as zf:
        for info in zf.infolist():
            name = rel_key(info.filename)
            if not is_text_file(name, cfg):
                continue
            try:
                raw = zf.read(info.filename).decode("utf-8")
            except UnicodeDecodeError:
                continue

            if not name.endswith(".json"):
                for m in ATTR_RE.finditer(raw):
                    attr, val = m.group(1), m.group(3)
                    if attr in _all_title_attrs(cfg) and cjk.search(val):
                        values[val] += 1
            else:
                try:
                    data = json.loads(raw)
                except Exception:
                    continue
                keys = set(cfg.get("json_title_keys", []))

                def walk(o):
                    if isinstance(o, dict):
                        for k, v in o.items():
                            if k in keys and isinstance(v, str) and cjk.search(v):
                                values[v] += 1
                            else:
                                walk(v)
                    elif isinstance(o, list):
                        for v in o:
                            walk(v)

                walk(data)
    return list(values)


def _all_title_attrs(cfg: Mapping) -> set:
    out = set()
    for attrs in cfg.get("title_attributes", {}).values():
        out.update(attrs)
    return out


# ---------------------------------------------------------------------------
# Apply (toolkit `apply`, adapted: translate callbacks, no workdir)
# ---------------------------------------------------------------------------

def apply_package_translations(
    package_bytes: bytes,
    title_map: Mapping[str, str],
    cfg: Optional[Mapping] = None,
    source_lang: Optional[str] = None,
    target_lang: Optional[str] = None,
    pretty_json: bool = False,
) -> Tuple[bytes, dict]:
    """Switch language fields and apply title translations, preserving structure.

    ``title_map`` maps a source-language title string to its translation.
    Text nodes are intentionally NOT touched here: the host module's lxml
    ``_translate_dita_xml`` already translated them. This function only does the
    deterministic surgery that lxml path skipped.

    Returns ``(new_package_bytes, stats)``.
    """
    cfg = cfg or load_config()
    cjk = cjk_re(cfg)
    src = source_lang or cfg.get("source_lang", "zh-CN")
    tgt = target_lang or cfg.get("target_lang", "en-US")
    lang_attrs = set(cfg.get("language_attributes", []))
    source_lang_attrs = set(cfg.get("source_language_attributes", []))
    stats: Counter = Counter()

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as zin, \
            zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            name = rel_key(info.filename)
            new_data = data

            if is_text_file(name, cfg):
                if name.endswith(".json"):
                    try:
                        obj = json.loads(data.decode("utf-8"))
                    except Exception:
                        obj = None
                    if obj is not None:
                        jlang = set(cfg.get("json_language_keys", []))
                        jsrc = set(cfg.get("json_source_language_keys", []))
                        jtitle = set(cfg.get("json_title_keys", []))

                        def walk(o):
                            if isinstance(o, dict):
                                for k, v in o.items():
                                    if k in jsrc:
                                        continue
                                    if k in jlang and v == src:
                                        o[k] = tgt
                                        stats["json_lang"] += 1
                                    elif k in jtitle and isinstance(v, str) and cjk.search(v) and v in title_map:
                                        o[k] = xml_safe(title_map[v])
                                        stats["json_title"] += 1
                                    else:
                                        walk(v)
                            elif isinstance(o, list):
                                for v in o:
                                    walk(v)

                        walk(obj)
                        if pretty_json:
                            new_data = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
                        else:
                            new_data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                else:
                    try:
                        raw = data.decode("utf-8")
                    except UnicodeDecodeError:
                        raw = None
                    if raw is not None:
                        title_attrs = matched_attr_names(cfg, name)
                        pieces = []
                        for kind, tok in tokenize(raw):
                            if kind == "tag":
                                def repl(m):
                                    attr, eq, val = m.group(1), m.group(2), m.group(3)
                                    if attr in source_lang_attrs:
                                        return m.group(0)
                                    if attr in lang_attrs and val == src:
                                        stats["lang"] += 1
                                        return "%s%s\"%s\"" % (attr, eq, tgt)
                                    if attr in title_attrs and cjk.search(val) and val in title_map:
                                        stats["title_attr"] += 1
                                        return "%s%s\"%s\"" % (attr, eq, xml_safe(title_map[val]))
                                    return m.group(0)

                                pieces.append(ATTR_RE.sub(repl, tok))
                            else:
                                pieces.append(tok)
                        new_data = "".join(pieces).encode("utf-8")

            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zi.internal_attr = info.internal_attr
            zi.create_system = info.create_system
            zout.writestr(zi, new_data)

    return out.getvalue(), dict(stats)


# ---------------------------------------------------------------------------
# conref repair (toolkit `fix-conref`)
# ---------------------------------------------------------------------------

def fix_conrefs(package_bytes: bytes, cfg: Optional[Mapping] = None) -> Tuple[bytes, dict]:
    """Convert master-scheme conrefs to local file references."""
    cfg = cfg or load_config()
    scheme = cfg.get("conref_master_scheme", "com.imecms.doc.XMLDocumentMaster")
    conref_attr = cfg.get("conref_attr", "conref")

    entries: List[Tuple[zipfile.ZipInfo, bytes]] = []
    topic_to_file: Dict[str, str] = {}
    with zipfile.ZipFile(io.BytesIO(package_bytes), "r") as zf:
        for info in zf.infolist():
            data = zf.read(info.filename)
            entries.append((info, data))
            name = rel_key(info.filename)
            if name.endswith(".dita"):
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    continue
                m = re.search(r"id=\"(topic-[^\"]+)\"", text)
                if m:
                    topic_to_file[m.group(1)] = name

    pattern = re.compile(r"([^\"#]*#)([^/]+)(/[^\"]*)")
    changed = 0
    unresolved: List[str] = []
    rebuilt: List[Tuple[zipfile.ZipInfo, bytes]] = []

    for info, data in entries:
        name = rel_key(info.filename)
        if name.endswith(".dita"):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                text = None
            if text is not None and scheme in text:
                def repl(m):
                    nonlocal changed
                    val = m.group(1)
                    if scheme not in val:
                        return m.group(0)
                    pm = pattern.search(val)
                    if not pm:
                        unresolved.append(val)
                        return m.group(0)
                    topic = pm.group(2)
                    target = topic_to_file.get(topic)
                    if not target:
                        unresolved.append(val)
                        return m.group(0)
                    changed += 1
                    return '%s="%s"' % (conref_attr, target + "#" + topic + pm.group(3))

                text = re.sub(r'%s\s*=\s*"([^"]*)"' % re.escape(conref_attr), repl, text)
                data = text.encode("utf-8")

        zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zi.internal_attr = info.internal_attr
        zi.create_system = info.create_system
        rebuilt.append((zi, data))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zo:
        for zi, data in rebuilt:
            zo.writestr(zi, data)

    return out.getvalue(), {"conref_rewritten": changed, "unresolved": unresolved[:20]}


# ---------------------------------------------------------------------------
# Verification (toolkit `verify`)
# ---------------------------------------------------------------------------

def _norm_tokens(raw: str, cfg: Mapping, normalize_attrs: set) -> List[str]:
    lang_attrs = set(cfg.get("language_attributes", []))
    out = []
    for kind, tok in tokenize(raw):
        if kind == "tag":
            out.append(ATTR_RE.sub(
                lambda m: m.group(1) + m.group(2) + '"V"'
                if m.group(1) in lang_attrs or m.group(1) in normalize_attrs
                else m.group(0), tok))
    return out


def verify_package(source_bytes: bytes, output_bytes: bytes,
                   cfg: Optional[Mapping] = None) -> Tuple[bool, List[str]]:
    """Return (passed, failures). Verifies structure preservation end to end."""
    cfg = cfg or load_config()
    cjk = cjk_re(cfg)
    failures: List[str] = []

    a = zipfile.ZipFile(io.BytesIO(source_bytes))
    b = zipfile.ZipFile(io.BytesIO(output_bytes))
    na = [rel_key(x.filename) for x in a.infolist()]
    nb = [rel_key(x.filename) for x in b.infolist()]
    if na != nb:
        failures.append("entry names/order differ")

    for name in na:
        if name.endswith(tuple(cfg.get("text_file_extensions", []))):
            continue
        if name in nb and a.read(name) != b.read(name):
            failures.append("binary entry changed: " + name)

    title_attrs = _all_title_attrs(cfg)
    json_title = set(cfg.get("json_title_keys", []))
    jlang = set(cfg.get("json_language_keys", []))
    jsrc = set(cfg.get("json_source_language_keys", []))
    conref_attr = cfg.get("conref_attr", "conref")
    scheme = cfg.get("conref_master_scheme", "com.imecms.doc.XMLDocumentMaster")
    src_lang = cfg.get("source_lang", "zh-CN")

    for name in nb:
        if not is_text_file(name, cfg):
            continue
        try:
            raw = b.read(name).decode("utf-8")
        except UnicodeDecodeError:
            failures.append("invalid utf-8: " + name)
            continue
        if name.endswith(".json"):
            try:
                obj = json.loads(raw)
            except Exception as e:
                failures.append("invalid JSON %s: %s" % (name, e))
                continue

            def walk(o):
                if isinstance(o, dict):
                    for k, v in o.items():
                        if k in jlang and v == src_lang:
                            failures.append("source lang in %s key %s" % (name, k))
                        if k in jsrc and v != src_lang:
                            failures.append("sourceLang altered in %s key %s" % (name, k))
                        if k in json_title and isinstance(v, str) and cjk.search(v):
                            failures.append("CJK in JSON title %s: %s" % (name, k))
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)

            walk(obj)
            continue

        if name.endswith((".dita", ".ditamap", ".xml")):
            try:
                ET.fromstring(raw)
            except Exception as e:
                failures.append("invalid XML %s: %s" % (name, e))
            if name in na:
                before = a.read(name).decode("utf-8", "replace")
                norm_set = title_attrs | {conref_attr}
                if _norm_tokens(before, cfg, norm_set) != _norm_tokens(raw, cfg, norm_set):
                    failures.append("tags/non-title attrs changed: " + name)
            left = [tok[:40] for kind, tok in tokenize(raw)
                    if kind == "text" and cjk.search(tok)]
            if left:
                failures.append("CJK left in text nodes of %s (%d): %s" % (name, len(left), left[:3]))
            if scheme in raw:
                failures.append("master-scheme conref remains: " + name)

    total = bad = 0
    for name in nb:
        if not name.endswith(".dita"):
            continue
        try:
            raw = b.read(name).decode("utf-8")
        except UnicodeDecodeError:
            continue
        for m in re.finditer(r'%s="([^"]*)"' % re.escape(conref_attr), raw):
            total += 1
            val = m.group(1)
            pm = re.match(r"([^#]+)#([^/]+)/(.+)$", val)
            if not pm or pm.group(1) not in nb:
                bad += 1
                continue
            target = b.read(pm.group(1)).decode("utf-8", "replace")
            if 'id="%s"' % pm.group(2) not in target or 'id="%s"' % pm.group(3) not in target:
                bad += 1
    if bad:
        failures.append("%d unresolvable conrefs (of %d)" % (bad, total))

    a.close()
    b.close()
    return (not failures), failures


# ---------------------------------------------------------------------------
# High-level orchestration for the host pipeline
# ---------------------------------------------------------------------------

def finalize_package(
    translated_bytes: bytes,
    title_translate: Callable[[str], str],
    cfg: Optional[Mapping] = None,
    source_lang: Optional[str] = None,
    target_lang: Optional[str] = None,
    source_bytes: Optional[bytes] = None,
    verify: bool = True,
) -> dict:
    """One-call DITA enhancement used by ``api/translation.py``.

    Steps: collect title strings -> translate via callback -> apply language
    fields + titles -> repair conrefs -> optionally verify against source.

    Returns a dict: ``{"package": bytes, "stats": {...}, "verify": {...}}``.
    ``package`` is always usable even when verification fails; the caller
    decides whether to surface the warning.
    """
    cfg = cfg or load_config()
    src_titles = collect_title_values(translated_bytes, cfg)
    title_map = {}
    for s in src_titles:
        try:
            t = title_translate(s)
        except Exception:
            t = ""
        if t and t.strip():
            title_map[s] = t.strip()

    applied, stats = apply_package_translations(
        translated_bytes, title_map, cfg,
        source_lang=source_lang, target_lang=target_lang,
    )
    fixed, conref_stats = fix_conrefs(applied, cfg)
    stats.update(conref_stats)

    verify_result = {"performed": False, "passed": None, "failures": []}
    if verify and source_bytes is not None:
        passed, failures = verify_package(source_bytes, fixed, cfg)
        verify_result = {"performed": True, "passed": passed, "failures": failures[:40]}

    return {"package": fixed, "stats": stats, "verify": verify_result}
