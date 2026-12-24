# -*- coding: utf-8 -*-
"""翻译统计报告生成器（Markdown + 机器可读 JSON）。

在 document-translation 翻译流程中，用带 tm_match 字段的 pairs JSON 调 MCP，
得到每段的 source / target / tm_match，再交给本脚本生成统计报告。

输出位置：<工作区根>/TransStatics/<报告名>.md 与 <报告名>_统计.json
  - 工作区约定：<工作区根>/Source 放原文件、<工作区根>/Target 放译文、<工作区根>/TransStatics 放统计报告。
  - 可由 --workspace-dir 指定工作区根，或由 --source-dir 指向 Source 目录自动推导同级 TransStatics；
    不写死任何本机绝对路径。
  - 单文件 <stem>_统计报告.md
  - 多文档 批量翻译统计报告_<YYYYMMDD_HHMMSS>.md

统计口径（四类互斥，合计 = 总字数；优先级 TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译）：
  - 字数按**源文本**统计：中文/日文/韩文等 CJK 字符逐字计 1，连续英文单词或数字串计 1，
    空白与标点不计。
  - TM 匹配字数：tm_match=true 的段落字数（Dify 侧标注的 100% 知识库记忆库命中）。
  - 文档内重复字数：非 TM 段落中，source 规范化后与本文更早段落完全相同的重复出现部分
    （首次出现不计重复，后续每次出现计重复）。
  - 跨文档重复字数：非 TM、非文档内重复的段落中，source 规范化后与同批次其他文档出现过的
    段落完全相同的重复出现部分（以首次出现的文档为准，其余文档中的出现计入跨文档重复）。
  - AI 翻译字数（净）：其余段落字数，即既非 TM 命中、也非重复的净 AI 生成部分。
  - 另给「两分法对照」：TM 匹配 vs 非 TM（AI 翻译 + 两类重复），兼容早期口径。
  - 规范化规则：去除首尾空白、把连续空白折叠为一个空格，区分大小写；重复判定基于源文本，
    不依赖译文，也不跨批次、不跨使用者。

输入 JSON 支持三种形态：
  1) {"document": "a.docx", "pairs": [{"source":..., "target":..., "tm_match": true}, ...]}
  2) {"documents": [{"document": "a.docx", "pairs": [...]}, {"document": "b.pdf", "pairs": [...]}]}
  3) [{"source":..., "target":..., "tm_match": true}, ...]   # 单文档，需 --name 指定名称

用法：
  python scripts/trans_statics.py pairs.json --workspace-dir "D:/翻译工作区"
  python scripts/trans_statics.py pairs.json --source-dir "D:/翻译工作区/Source"
  python scripts/trans_statics.py batch.json --stat-dir "D:/翻译工作区/TransStatics" --name "DHF清单统计"
  python scripts/trans_statics.py batch.json --workspace-dir "D:/翻译工作区" --submitter "张三"
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")
_WORD = re.compile(r"[A-Za-z0-9]+(?:['_-][A-Za-z0-9]+)*")

CATEGORIES = ("tm", "intra", "cross", "ai")
LABELS = {
    "tm": "TM 匹配",
    "intra": "文档内重复",
    "cross": "跨文档重复",
    "ai": "AI 翻译（净）",
}


def count_words(text: str) -> int:
    """源文本字数：CJK 逐字计 1，英文单词/数字串计 1，空白与标点不计。"""
    s = str(text or "")
    return len(_CJK.findall(s)) + len(_WORD.findall(s))


def norm_source(text: str) -> str:
    """重复判定用源文本规范化：去首尾空白 + 折叠连续空白，区分大小写。"""
    return re.sub(r"\s+", " ", str(text or "").strip())


def norm_pairs(data) -> list[dict]:
    """把各种输入形态归一化为 [{source, target, tm_match}]。"""
    out = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        src = str(item.get("source") or "")
        if not src.strip():
            continue
        out.append({
            "source": src,
            "target": str(item.get("target") or ""),
            "tm_match": bool(item.get("tm_match")),
        })
    return out


def parse_input(path: str) -> list[tuple[str, list[dict]]]:
    """返回 [(文档名, pairs), ...]。"""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if isinstance(data, dict) and "documents" in data:
        return [(str(d.get("document") or "未命名文档"), norm_pairs(d.get("pairs")))
                for d in data["documents"]]
    if isinstance(data, dict) and "pairs" in data:
        return [(str(data.get("document") or "未命名文本"), norm_pairs(data["pairs"]))]
    if isinstance(data, list):
        return [("未命名文本", norm_pairs(data))]
    raise ValueError("输入 JSON 需为 {pairs:[...]}、{documents:[...]} 或 [...]")


def classify(docs: list[tuple[str, list[dict]]]) -> list[tuple[str, list[dict]]]:
    """按优先级为每段打类别：tm > intra > cross > ai。

    四类互斥，保证总字数 = 四类字数之和。
    """
    enriched = []
    for doc, pairs in docs:
        seen_in_doc = set()
        rows = []
        for p in pairs:
            key = norm_source(p["source"])
            row = dict(p)
            row["key"] = key
            if p["tm_match"]:
                row["cat"] = "tm"
            elif key in seen_in_doc:
                row["cat"] = "intra"
            else:
                seen_in_doc.add(key)
                row["cat"] = None  # 待跨文档判定
            rows.append(row)
        enriched.append((doc, rows))

    # 跨文档重复：以首次出现该 source 的文档为准，其余文档中的出现计为跨文档重复
    first_doc = {}
    for idx, (_, rows) in enumerate(enriched):
        for row in rows:
            if row["cat"] is None and row["key"]:
                first_doc.setdefault(row["key"], idx)
    for idx, (_, rows) in enumerate(enriched):
        for row in rows:
            if row["cat"] is None:
                row["cat"] = "cross" if first_doc.get(row["key"], idx) != idx else "ai"
    return enriched


def stat_of(pairs: list[dict]) -> dict:
    s = {"segments": len(pairs), "total": 0}
    for c in CATEGORIES:
        s[c] = 0
    for p in pairs:
        w = count_words(p["source"])
        s["total"] += w
        s[p["cat"]] += w
    s["non_tm"] = s["intra"] + s["cross"] + s["ai"]
    for c in CATEGORIES:
        s[c + "_pct"] = (s[c] / s["total"] * 100) if s["total"] else 0.0
    s["non_tm_pct"] = (s["non_tm"] / s["total"] * 100) if s["total"] else 0.0
    return s


def bar(pct: float, width: int = 20) -> str:
    filled = int(round(pct / 100 * width))
    return "█" * filled + "░" * (width - filled)


def fmt(n: int) -> str:
    return f"{n:,}"


def pad_label(text: str, width: int = 14) -> str:
    """按终端显示宽度左对齐（CJK 宽 2，ASCII 宽 1）。"""
    used = sum(2 if ord(ch) > 127 else 1 for ch in text)
    return text + " " * max(1, width - used)


def bars_of(s: dict) -> list[str]:
    return [
        f"{pad_label(LABELS[c])}{bar(s[c + '_pct'])} {s[c + '_pct']:.1f}%  ({fmt(s[c])} 字)"
        for c in CATEGORIES
    ]


def build_report(docs: list[tuple[str, list[dict]]], name: str, now: datetime.datetime,
                 submitter: str = "") -> str:
    multi = len(docs) > 1
    overall = stat_of([p for _, pairs in docs for p in pairs])
    per = [(doc, stat_of(pairs)) for doc, pairs in docs]
    sub_line = f"　|　提交者：{submitter}" if submitter else ""

    lines = [
        "# 翻译统计报告",
        "",
        f"> 生成时间：{now:%Y-%m-%d %H:%M:%S}　|　统计对象：{name}　|　文档数：{len(docs)}{sub_line}",
        "> 统计口径：按**源文本**计字数（中文逐字计 1，英文单词/数字串计 1，空白与标点不计）；"
        "四类互斥且合计等于总字数，判定优先级为 TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译（净）。"
        "TM 匹配来自 Dify 侧标注的 100% 记忆库命中；重复按源文本规范化后完全相同判定，仅统计本批次内重复。",
        "",
        "---",
        "",
        "## 一、总览（本次翻译合计）",
        "",
        "> 数据看板：总字数 **{total} 字**　|　TM 匹配 **{tm} 字（{tm_pct:.1f}%）**"
        "　|　文档内重复 **{intra} 字（{intra_pct:.1f}%）**"
        "　|　跨文档重复 **{cross} 字（{cross_pct:.1f}%）**"
        "　|　AI 翻译（净） **{ai} 字（{ai_pct:.1f}%）**".format(
            total=fmt(overall["total"]),
            tm=fmt(overall["tm"]), tm_pct=overall["tm_pct"],
            intra=fmt(overall["intra"]), intra_pct=overall["intra_pct"],
            cross=fmt(overall["cross"]), cross_pct=overall["cross_pct"],
            ai=fmt(overall["ai"]), ai_pct=overall["ai_pct"],
        ),
        "",
        "| 总字数 | TM 匹配字数 | 文档内重复字数 | 跨文档重复字数 | AI 翻译字数（净） | TM 占比 | 文档内重复占比 | 跨文档重复占比 | AI 翻译占比 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        f"| {fmt(overall['total'])} 字 | {fmt(overall['tm'])} 字 | {fmt(overall['intra'])} 字 | "
        f"{fmt(overall['cross'])} 字 | {fmt(overall['ai'])} 字 | "
        f"{overall['tm_pct']:.1f}% | {overall['intra_pct']:.1f}% | "
        f"{overall['cross_pct']:.1f}% | {overall['ai_pct']:.1f}% |",
        "",
        f"> 两分法对照：TM 匹配 **{fmt(overall['tm'])} 字（{overall['tm_pct']:.1f}%）**；"
        f"非 TM（AI 翻译 + 两类重复）**{fmt(overall['non_tm'])} 字（{overall['non_tm_pct']:.1f}%）**。",
        "",
        "```text",
        *bars_of(overall),
        "```",
        "",
        "```mermaid",
        "pie showData",
        "    title 字数构成：TM 匹配 / 文档内重复 / 跨文档重复 / AI 翻译",
    ]
    for c in CATEGORIES:
        if overall[c] > 0:
            lines.append(f'    "{LABELS[c]}" : {overall[c]}')
    lines += ["```", ""]

    if multi:
        lines += [
            "---",
            "",
            "## 二、按文档分别统计",
            "",
            "| 文档 | 总字数 | TM 匹配 | 文档内重复 | 跨文档重复 | AI 翻译（净） | TM 占比 | 文档内重复占比 | 跨文档重复占比 | AI 占比 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for doc, s in per:
            lines.append(
                f"| {doc} | {fmt(s['total'])} 字 | {fmt(s['tm'])} 字 | {fmt(s['intra'])} 字 | "
                f"{fmt(s['cross'])} 字 | {fmt(s['ai'])} 字 | "
                f"{s['tm_pct']:.1f}% | {s['intra_pct']:.1f}% | {s['cross_pct']:.1f}% | {s['ai_pct']:.1f}% |"
            )
        lines += ["", "### 各文档占比图示", ""]
        for doc, s in per:
            lines += [
                f"**{doc}**（共 {fmt(s['total'])} 字）",
                "",
                "```text",
                *bars_of(s),
                "```",
                "",
            ]
    else:
        doc, s = per[0]
        lines += [
            "---",
            "",
            "## 二、单文档明细",
            "",
            f"- 文档：`{doc}`　|　段落数：{s['segments']}",
            f"- 总字数：{fmt(s['total'])} 字",
            f"- TM 匹配：{fmt(s['tm'])} 字（{s['tm_pct']:.1f}%）",
            f"- 文档内重复：{fmt(s['intra'])} 字（{s['intra_pct']:.1f}%）",
            f"- 跨文档重复：{fmt(s['cross'])} 字（{s['cross_pct']:.1f}%）",
            f"- AI 翻译（净）：{fmt(s['ai'])} 字（{s['ai_pct']:.1f}%）",
            "",
        ]

    lines += [
        "---",
        "",
        "> 本报告由 document-translation 的统计模块自动生成；"
        "TM 匹配口径由 Dify 知识库维护，如需调整术语或记忆库，请联系知识库维护人。",
        "",
    ]
    return "\n".join(lines)


def build_stats_json(docs: list[tuple[str, list[dict]]], name: str, now: datetime.datetime,
                     submitter: str = "", batch_id: str = "") -> dict:
    """输出机器可读统计结果，供人工汇总或未来服务端上报使用。"""
    overall = stat_of([p for _, pairs in docs for p in pairs])
    return {
        "schema": "document-translation.stats/v1",
        "batch_id": batch_id or now.strftime("%Y%m%d_%H%M%S"),
        "submitter": submitter or "未署名",
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "name": name,
        "document_count": len(docs),
        "overall": overall,
        "documents": [{"document": doc, "stats": stat_of(pairs)} for doc, pairs in docs],
    }


def workspace_dirs(workspace_dir="", source_dir=""):
    """推导工作区三目录：Source（原文件）/ Target（译文）/ TransStatics（统计报告）。

    公共包不写死任何本机绝对路径；由调用方按实际工作区传入。
    """
    if workspace_dir:
        root = os.path.abspath(workspace_dir)
    elif source_dir and os.path.basename(os.path.abspath(source_dir).rstrip("\\/")).lower() == "source":
        root = os.path.dirname(os.path.abspath(source_dir))
    else:
        return None
    return {
        "source": os.path.join(root, "Source"),
        "target": os.path.join(root, "Target"),
        "statics": os.path.join(root, "TransStatics"),
    }


def resolve_stat_dir(workspace_dir="", source_dir="", stat_dir="", input_path=""):
    """按优先级确定统计报告输出目录。"""
    if stat_dir:
        return stat_dir
    dirs = workspace_dirs(workspace_dir, source_dir)
    if dirs:
        return dirs["statics"]
    base_dir = source_dir or os.path.dirname(os.path.abspath(input_path))
    return os.path.join(base_dir, "TransStatics")


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 Markdown 翻译统计报告与统计 JSON")
    ap.add_argument("input", help="pairs JSON 路径（含 tm_match 字段）")
    ap.add_argument("--workspace-dir", default="", help="工作区根目录（其下 Source / Target / TransStatics 并列）")
    ap.add_argument("--source-dir", default="", help="Source 目录（自动推导同级 TransStatics）；兼容旧用法")
    ap.add_argument("--stat-dir", default="", help="直接指定统计报告输出目录（最高优先级）")
    ap.add_argument("--name", default="", help="报告名（不含 .md）；默认按输入文件/文档名生成")
    ap.add_argument("--submitter", default="", help="提交者标识（用于人工汇总 / 服务端统计）")
    ap.add_argument("--batch-id", default="", help="批次号（用于人工汇总 / 服务端统计）")
    ap.add_argument("--stats-json", default="", help="统计 JSON 输出路径；默认与报告同目录同名 _统计.json")
    args = ap.parse_args(argv)

    try:
        docs = parse_input(args.input)
    except Exception as exc:
        print("ERROR: 解析输入失败: %s" % exc, file=sys.stderr)
        return 2

    docs = classify(docs)
    now = datetime.datetime.now()
    stat_dir = resolve_stat_dir(args.workspace_dir, args.source_dir, args.stat_dir, args.input)
    os.makedirs(stat_dir, exist_ok=True)

    if args.name:
        stem = args.name
    elif len(docs) == 1 and docs[0][0] not in ("未命名文本", "未命名文档"):
        stem = os.path.splitext(os.path.basename(docs[0][0]))[0] + "_统计报告"
    else:
        stem = "批量翻译统计报告_" + now.strftime("%Y%m%d_%H%M%S")

    out = os.path.join(stat_dir, stem + ".md")
    report = build_report(docs, stem, now, args.submitter)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)

    json_out = args.stats_json or os.path.join(stat_dir, stem + "_统计.json")
    payload = build_stats_json(docs, stem, now, args.submitter, args.batch_id)
    with open(json_out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("OK: %s -> %s" % (len(docs), out))
    print("OK: stats JSON -> %s" % json_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
