# -*- coding: utf-8 -*-
"""标题 / 表头 Sentence case（句首大写）规范化组件。

规则：所有标题类与表格表头译文采用 Sentence case —— 仅标题首词（以及
"Chapter 1" / "Table 1-1" / "1.1" 等编号前缀后的第一个词）首字母大写，
其余普通全称词小写；Sentence case 仅作用于全称单词，缩略语与缩写词
（含全大写缩写、内部大写缩写、型号/货号、单位符号）一律原样保留
（如 MGISP-960、DNA、gDNA、PCR、WGS、μL、mL、Buffer CW1、CWBIO、
Proteinase K、MagBeads V3）。

供 bilingual_export.py 与 docx_replace.py 在组装时调用，保证即使 MCP 返回
Title Case 也能统一规范化为 Sentence case。
"""
from __future__ import annotations

import re

_WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

# 通用技术缩写 / 品牌 / 试剂专名 / 单位符号（不区分大小写地保护）
_PROTECT_BASE = {
    "mgi", "mgisp", "mgisp-960", "mgisp-100", "cwbio", "cw", "dna", "gdna",
    "rna", "dnb", "pcr", "wgs", "pe", "t7", "rnase", "rnasea", "dnase",
    "nuclease-free", "buffer", "proteinase", "magbeads", "pos", "wdesigner",
    "wechat", "wfex", "py", "rv", "sv", "cwbio-cw", "mgi-service",
    "mgi-tech", "www.mgi-tech.com",
    # 单位与常见实验缩写
    "μl", "ul", "ml", "mg", "μg", "ug", "ng", "kb", "bp", "rpm", "min",
    "edta", "tris", "hcl", "nacl", "pbs", "etoh", "eb", "cw1", "cw2", "cw3",
    "k", "od", "rt", "dna", "cdna", "mrna", "qpcr", "rt-pcr", "ngs", "dnbseq",
}

# 固定译法（源段落精确匹配时优先采用，不受模型自由发挥影响）
FIXED_TERMS = {
    "目录": "Contents",
    "注意事项": "Precautions",
}

# 术语级固定译法：源段落含该术语时，将译文中对应英文表达统一替换；
# 首字母大小写由出现位置决定（句首 / 标签冒号后大写，句中保持小写）。
TERM_TRANSLATIONS = {
    "生产地址": "address",
    "地址": "address",
}
_ADDRESS_EN_RE = re.compile(r"(?:(?:Manufacturing|Production|Mailing)\s+)?Address\b", re.I)

_TITLE_STYLE_HINTS = ("heading", "标题", "toc", "caption", "title", "目录")
_PREFIX_RE = re.compile(
    r"^(?:(?:Chapter|Ch\.|Section|Sec\.|Table|Tab\.|Figure|Fig\.|Appendix)\s*"
    r"[A-Z0-9][A-Za-z0-9.\-]*\s*|\d+(?:\.\d+)+\s*)"
)
# 允许 μ、° 作为词首，保证 μL、°C 作为一个整体被识别并保留原大小写
_WORD_RE = re.compile(r"[A-Za-zμ°][A-Za-z0-9\-_./]*")


def style_name_map(document) -> dict:
    """从 word/styles.xml 建立 styleId -> 样式名 映射。"""
    result = {}
    for part in document.part.package.parts:
        part_name = str(getattr(part, "partname", "") or "")
        if not part_name.endswith("/word/styles.xml"):
            continue
        element = getattr(part, "element", None)
        if element is None:
            continue
        for st in element.iter(f"{_WORD_NS}style"):
            sid = st.get(f"{_WORD_NS}styleId")
            name_el = st.find(f"{_WORD_NS}name")
            name = name_el.get(f"{_WORD_NS}val") if name_el is not None else ""
            if sid and name:
                result[sid] = name
    return result


def is_table_header_paragraph(para, source_text: str = "") -> bool:
    """判断段落是否位于表格表头行（首行或 w:tblHeader 重复表头行）。"""
    tr = para.getparent()
    while tr is not None and tr.tag != f"{_WORD_NS}tr":
        tr = tr.getparent()
    if tr is None:
        return False
    tbl = tr.getparent()
    if tbl is None or tbl.tag != f"{_WORD_NS}tbl":
        return False
    trPr = tr.find(f"{_WORD_NS}trPr")
    is_repeat_header = trPr is not None and trPr.find(f"{_WORD_NS}tblHeader") is not None
    first_row = next((r for r in tbl if r.tag == f"{_WORD_NS}tr"), None)
    is_first_row = first_row is tr
    if not (is_repeat_header or is_first_row):
        return False
    s = (source_text or "").strip()
    # 排除表首的说明性标签行（如"软件版本：1.8.0.323及以上"）
    return bool(s) and len(s) <= 60 and not re.search(r"[。：:]", s)


def _has_ancestor(el, tag: str) -> bool:
    cur = el.getparent()
    while cur is not None:
        if cur.tag == tag:
            return True
        cur = cur.getparent()
    return False


def is_title_paragraph(para, style_names: dict, source_text: str = "") -> bool:
    """判断段落是否为标题类条目（标题 / 图表题 / 表头 / 文本框条目 / 表格单元格条目 / 居中短行）。"""
    if is_table_header_paragraph(para, source_text):
        return True
    pPr = para.find(f"{_WORD_NS}pPr")
    if pPr is not None:
        pStyle = pPr.find(f"{_WORD_NS}pStyle")
        if pStyle is not None:
            sid = pStyle.get(f"{_WORD_NS}val") or ""
            name = (style_names.get(sid, "") or sid).lower()
            # 排除字符样式，只看段落样式名中的标题线索
            if any(h in name for h in _TITLE_STYLE_HINTS):
                return True
        jc = pPr.find(f"{_WORD_NS}jc")
        if jc is not None and jc.get(f"{_WORD_NS}val") == "center":
            s = (source_text or "").strip()
            if s and len(s) <= 120 and not s.endswith(("。", ".", "：", ":")):
                return True
    s = (source_text or "").strip()
    if s and len(s) <= 120 and not s.endswith(("。", ".", "：", ":")):
        if re.match(r"^(?:第[一二三四五六七八九十\d]+章|Chapter\s+\d+|"
                    r"表\s*\d|图\s*\d|Table\s+\d|Figure\s+\d|Fig\.\s*\d|\d+\.\d+\s)", s, re.I):
            return True
        # 封面/文档大标题（常位于文本框内、无标题样式）
        if re.search(r"(说明书|操作说明|使用手册|技术手册|操作指南|Instruction\s+Manual|User\s+Manual)", s, re.I):
            return True
        # 文本框内条目（封面标题、版本信息标签）与表格单元格内条目（表头与数据项）：
        # 排除完整句子（长句或句末标点），避免误伤正文描述
        if _has_ancestor(para, f"{_WORD_NS}txbxContent") or _has_ancestor(para, f"{_WORD_NS}tc"):
            return True
    return False


def _protected_words(source_text: str) -> set:
    words = set(_PROTECT_BASE)
    for token in _WORD_RE.findall(source_text or ""):
        if re.search(r"[A-Z]", token):
            words.add(token.lower())
    return words


def _is_abbreviation(word: str) -> bool:
    """判断是否为缩略语/缩写词（Sentence case 不适用于这类词，须原样保留）。

    按连字符 / 斜杠 / 句点分段判定，避免 Customer-Supplied、Volume/Well 这类
    全称复合词因段首大写被误判为缩写。
    """
    if not word:
        return False
    if word.lower() in _PROTECT_BASE:
        return True
    for seg in (s for s in re.split(r"[-/.]", word) if s):
        letters = [c for c in seg if c.isalpha()]
        if not letters:
            continue
        # 全大写缩写：DNA、PCR、WGS、RNA、PE、DNB、EB、MGISP 等
        if len(letters) >= 2 and all(c.isupper() for c in letters):
            return True
        # 内部大写缩写：gDNA、mRNA、μL、°C、e.g. 等
        if any(c.isupper() for c in seg[1:]):
            return True
        # 含大写字母与数字的型号/货号/代号：CW2504S、T7、PE150 等
        if re.search(r"[A-Z]", seg) and re.search(r"\d", seg):
            return True
    # 跨分隔符的型号/货号（如 2/7-MGISP-960）
    return bool(re.search(r"[A-Z]", word) and re.search(r"\d", word))


def _cap_word(word: str, at_sentence_start: bool, protect: set) -> str:
    low = word.lower()
    if low in protect or _is_abbreviation(word):
        return word
    parts = word.split("-")
    out = []
    for idx, part in enumerate(parts):
        pl = part.lower()
        if pl in protect or _is_abbreviation(part):
            out.append(part)
        elif idx == 0 and at_sentence_start:
            out.append(pl[:1].upper() + pl[1:])
        else:
            out.append(pl)
    return "-".join(out)


def apply_term_translations(text: str, source_text: str = "") -> str:
    """术语级固定译法：按源文术语统一译文用词，首字母大小写随位置而定。"""
    src = str(source_text or "")
    if not any(term in src for term in TERM_TRANSLATIONS):
        return text
    target = TERM_TRANSLATIONS.get("生产地址") if "生产地址" in src else TERM_TRANSLATIONS.get("地址")
    if not target:
        return text

    def repl(match):
        prefix = match.string[:match.start()].rstrip()
        at_start = (not prefix) or prefix.endswith((":", "：", ".", "。", ";", "；", "\n"))
        return target[:1].upper() + target[1:] if at_start else target

    return _ADDRESS_EN_RE.sub(repl, str(text))


def apply_fixed_terms(text: str, source_text: str = "") -> str:
    """源段落精确命中固定译法表时直接采用约定译法；否则应用术语级固定译法。"""
    key = (source_text or "").strip()
    if key in FIXED_TERMS:
        return FIXED_TERMS[key]
    return apply_term_translations(text, source_text)


def to_sentence_case(text: str, source_text: str = "") -> str:
    """把标题译文规整为 Sentence case，保留专名/型号/缩写/编号。"""
    if not text:
        return text
    protect = _protected_words(source_text)
    s = str(text)
    m = _PREFIX_RE.match(s)
    split = m.end() if m else 0
    prefix, rest = s[:split], s[split:]
    # 前缀已包含句首标记，rest 首个词仍按句首大写；
    # 若整体以数字开头（如 "8 Boxes"、"96-Well"），数字后的词不视为句首
    started = bool(re.match(r"^\s*\d", s))

    def repl(match):
        nonlocal started
        word = match.group(0)
        at_start = (not started) or (split > 0 and match.start() == 0)
        new_word = _cap_word(word, at_start, protect)
        started = True
        return new_word

    return prefix + _WORD_RE.sub(repl, rest)
