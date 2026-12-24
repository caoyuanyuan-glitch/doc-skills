# -*- coding: utf-8 -*-
"""翻译统计报告生成器（Markdown 格式）。

在 document-translation 翻译流程中，用带 tm_match 字段的 pairs JSON 调 MCP，
得到每段的 source / target / tm_match，再交给本脚本生成 md 统计报告。

输出位置：<原文件所在目录>/TransStatics/<报告名>.md
  - 单文件 <stem>_统计报告.md
  - 多文档 批量翻译统计报告_<YYYYMMDD_HHMMSS>.md

统计口径：
  - 字数按**源文本**统计：中文/日文/韩文等 CJK 字符逐字计 1，连续英文单词或数字串计 1，
    空白与标点不计。
  - tm_match=true 的段落字数计为「TM 匹配字数」，其余计为「AI 翻译字数」。
  - tm_match 由 Dify 侧在翻译时标注（100% 记忆库命中），属于知识库语义命中口径，
    不是本地精确字符串比对。

输入 JSON 支持三种形态：
  1) {"document": "a.docx", "pairs": [{"source":..., "target":..., "tm_match": true}, ...]}
  2) {"documents": [{"document": "a.docx", "pairs": [...]}, {"document": "b.pdf", "pairs": [...]}]}
  3) [{"source":..., "target":..., "tm_match": true}, ...]   # 单文档，需 --name 指定名称

用法：
  python scripts/trans_statics.py pairs.json --source-dir "D:/docs"
  python scripts/trans_statics.py batch.json --source-dir "D:/docs" --name "DHF清单统计"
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


def count_words(text: str) -> int:
    """源文本字数：CJK 逐字计 1，英文单词/数字串计 1，空白与标点不计。"""
    s = str(text or "")
    return len(_CJK.findall(s)) + len(_WORD.findall(s))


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


def stat_of(pairs: list[dict]) -> dict:
    total = sum(count_words(p["source"]) for p in pairs)
    tm = sum(count_words(p["source"]) for p in pairs if p["tm_match"])
    ai = total - tm
    return {
        "segments": len(pairs),
        "total": total,
        "ai": ai,
        "tm": tm,
        "ai_pct": (ai / total * 100) if total else 0.0,
        "tm_pct": (tm / total * 100) if total else 0.0,
    }


def bar(pct: float, width: int = 20) -> str:
    filled = int(round(pct / 100 * width))
    return "█" * filled + "░" * (width - filled)


def fmt(n: int) -> str:
    return f"{n:,}"


def build_report(docs: list[tuple[str, list[dict]]], name: str, now: datetime.datetime) -> str:
    multi = len(docs) > 1
    overall = stat_of([p for _, pairs in docs for p in pairs])
    per = [(doc, stat_of(pairs)) for doc, pairs in docs]

    lines = [
        "# 翻译统计报告",
        "",
        f"> 生成时间：{now:%Y-%m-%d %H:%M:%S}　|　统计对象：{name}　|　文档数：{len(docs)}",
        "> 统计口径：按**源文本**计字数（中文逐字计 1，英文单词/数字串计 1，空白与标点不计）；"
        "TM 匹配字数来自 Dify 侧在翻译时标注的 100% 记忆库命中，其余计为 AI 翻译字数。",
        "",
        "---",
        "",
        "## 一、总览（本次翻译合计）",
        "",
        f"> 数据看板：总字数 **{fmt(overall['total'])} 字**　|　AI 翻译 **{fmt(overall['ai'])} 字（{overall['ai_pct']:.1f}%）**"
        f"　|　TM 匹配（100% 记忆库命中）**{fmt(overall['tm'])} 字（{overall['tm_pct']:.1f}%）**",
        "",
        "| 总字数 | AI 翻译字数 | TM 匹配字数 | AI 翻译占比 | TM 匹配占比 |",
        "|---:|---:|---:|---:|---:|",
        f"| {fmt(overall['total'])} 字 | {fmt(overall['ai'])} 字 | {fmt(overall['tm'])} 字 | "
        f"{overall['ai_pct']:.1f}% | {overall['tm_pct']:.1f}% |",
        "",
        "```text",
        f"AI 翻译    {bar(overall['ai_pct'])} {overall['ai_pct']:.1f}%  ({fmt(overall['ai'])} 字)",
        f"TM 匹配    {bar(overall['tm_pct'])} {overall['tm_pct']:.1f}%  ({fmt(overall['tm'])} 字)",
        "```",
        "",
        "```mermaid",
        "pie showData",
        '    title AI 翻译 vs TM 匹配占比',
        f'    "AI 翻译" : {overall["ai"]}',
        f'    "TM 匹配" : {overall["tm"]}',
        "```",
        "",
    ]

    if multi:
        lines += [
            "---",
            "",
            "## 二、按文档分别统计",
            "",
            "| 文档 | 总字数 | AI 翻译字数 | TM 匹配字数 | AI 翻译占比 | TM 匹配占比 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for doc, s in per:
            lines.append(
                f"| {doc} | {fmt(s['total'])} 字 | {fmt(s['ai'])} 字 | {fmt(s['tm'])} 字 | "
                f"{s['ai_pct']:.1f}% | {s['tm_pct']:.1f}% |"
            )
        lines += ["", "### 各文档占比图示", ""]
        for doc, s in per:
            lines += [
                f"**{doc}**（共 {fmt(s['total'])} 字）",
                "",
                "```text",
                f"AI 翻译    {bar(s['ai_pct'])} {s['ai_pct']:.1f}%  ({fmt(s['ai'])} 字)",
                f"TM 匹配    {bar(s['tm_pct'])} {s['tm_pct']:.1f}%  ({fmt(s['tm'])} 字)",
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
            f"- 总字数：{fmt(s['total'])} 字；AI 翻译：{fmt(s['ai'])} 字（{s['ai_pct']:.1f}%）；"
            f"TM 匹配：{fmt(s['tm'])} 字（{s['tm_pct']:.1f}%）",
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 Markdown 翻译统计报告")
    ap.add_argument("input", help="pairs JSON 路径（含 tm_match 字段）")
    ap.add_argument("--source-dir", default="", help="原文件所在目录，报告写入其下 TransStatics 子目录")
    ap.add_argument("--name", default="", help="报告名（不含 .md）；默认按输入文件/文档名生成")
    args = ap.parse_args(argv)

    try:
        docs = parse_input(args.input)
    except Exception as exc:
        print("ERROR: 解析输入失败: %s" % exc, file=sys.stderr)
        return 2

    now = datetime.datetime.now()
    base_dir = args.source_dir or os.path.dirname(os.path.abspath(args.input))
    stat_dir = os.path.join(base_dir, "TransStatics")
    os.makedirs(stat_dir, exist_ok=True)

    if args.name:
        stem = args.name
    elif len(docs) == 1 and docs[0][0] not in ("未命名文本", "未命名文档"):
        stem = os.path.splitext(os.path.basename(docs[0][0]))[0] + "_统计报告"
    else:
        stem = "批量翻译统计报告_" + now.strftime("%Y%m%d_%H%M%S")

    out = os.path.join(stat_dir, stem + ".md")
    report = build_report(docs, stem, now)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print("OK: %s -> %s" % (len(docs), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
