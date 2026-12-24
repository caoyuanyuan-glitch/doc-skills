# -*- coding: utf-8 -*-
"""翻译统计人工汇总脚本（供 TM 维护人使用）。

把多位使用者各自生成的 `*_统计.json`（由 trans_statics.py 自动产出）汇总成一份
Markdown 汇总报告，包含总计、按提交者/批次、按文档三个层级的字数与占比。

用法：
  python scripts/stat_aggregate.py <统计JSON或目录> [...] -o <汇总报告.md>
  python scripts/stat_aggregate.py "D:/收集目录" -o "D:/汇总/翻译统计汇总.md" --out-json "D:/汇总/汇总.json"

说明：
  - 输入目录会递归查找 `*_统计.json`；同一文件只计入一次。
  - 汇总基于各使用者上报的统计 JSON，不读取任何他人的会话、源文件或译文正文。
  - 若后续接入服务端统计，本脚本的汇总 JSON 结构可直接作为服务端入库/展示的数据源。
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import sys

CATEGORIES = ("tm", "intra", "cross", "ai")
LABELS = {
    "tm": "TM 匹配",
    "intra": "文档内重复",
    "cross": "跨文档重复",
    "ai": "AI 翻译（净）",
}


def empty_stats() -> dict:
    s = {"segments": 0, "total": 0}
    for c in CATEGORIES:
        s[c] = 0
    return s


def add_stats(dst: dict, src: dict) -> None:
    for k in ("segments", "total") + CATEGORIES:
        dst[k] = dst.get(k, 0) + int(src.get(k, 0) or 0)


def finalize(s: dict) -> dict:
    s["non_tm"] = s["intra"] + s["cross"] + s["ai"]
    for c in CATEGORIES:
        s[c + "_pct"] = (s[c] / s["total"] * 100) if s["total"] else 0.0
    s["non_tm_pct"] = (s["non_tm"] / s["total"] * 100) if s["total"] else 0.0
    return s


def fmt(n: int) -> str:
    return f"{n:,}"


def pad_label(text: str, width: int = 14) -> str:
    used = sum(2 if ord(ch) > 127 else 1 for ch in text)
    return text + " " * max(1, width - used)


def bar(pct: float, width: int = 20) -> str:
    filled = int(round(pct / 100 * width))
    return "█" * filled + "░" * (width - filled)


def bars_of(s: dict) -> list[str]:
    return [
        f"{pad_label(LABELS[c])}{bar(s[c + '_pct'])} {s[c + '_pct']:.1f}%  ({fmt(s[c])} 字)"
        for c in CATEGORIES
    ]


def collect_json(paths: list[str]) -> list[dict]:
    found = []
    seen = set()
    for p in paths:
        if os.path.isdir(p):
            cand = sorted(glob.glob(os.path.join(p, "**", "*_统计.json"), recursive=True))
        else:
            cand = [p]
        for f in cand:
            ap = os.path.abspath(f)
            if ap in seen:
                continue
            seen.add(ap)
            if not os.path.isfile(ap):
                continue
            try:
                with open(ap, encoding="utf-8-sig") as fh:
                    data = json.load(fh)
                if isinstance(data, dict) and data.get("schema") == "document-translation.stats/v1":
                    data["_source_file"] = ap
                    found.append(data)
                else:
                    print("WARN: 跳过非本版本统计 JSON: %s" % ap, file=sys.stderr)
            except Exception as exc:
                print("WARN: 读取失败 %s: %s" % (ap, exc), file=sys.stderr)
    return found


def build_report(records: list[dict], now: datetime.datetime) -> tuple[str, dict]:
    overall = empty_stats()
    by_submitter = {}
    doc_rows = []
    batch_rows = []

    for r in records:
        sub = str(r.get("submitter") or "未署名")
        batch = str(r.get("batch_id") or "-")
        gen = str(r.get("generated_at") or "-")
        s = r.get("overall") or {}
        o = empty_stats()
        add_stats(o, s)
        add_stats(overall, o)
        key = (sub, batch)
        if key not in by_submitter:
            by_submitter[key] = {"submitter": sub, "batch_id": batch, "generated_at": gen,
                                 "document_count": 0, "stats": empty_stats()}
        by_submitter[key]["document_count"] += int(r.get("document_count") or len(r.get("documents") or []))
        add_stats(by_submitter[key]["stats"], o)
        for d in r.get("documents") or []:
            ds = empty_stats()
            add_stats(ds, d.get("stats") or {})
            doc_rows.append((sub, batch, str(d.get("document") or "未命名文档"), ds))

    finalize(overall)
    for v in by_submitter.values():
        finalize(v["stats"])
    for row in doc_rows:
        finalize(row[3])
    batch_rows = sorted(by_submitter.values(), key=lambda x: (x["submitter"], x["batch_id"]))

    submitters = sorted({v["submitter"] for v in by_submitter.values()})
    lines = [
        "# 翻译统计汇总报告（人工汇总）",
        "",
        f"> 汇总时间：{now:%Y-%m-%d %H:%M:%S}　|　统计批次：{len(records)}　|　提交者：{len(submitters)} 位　|　文档数：{len(doc_rows)}",
        "> 汇总口径：合并各使用者 `TransStatics/*_统计.json`；四类互斥（TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译净额），"
        "字数按源文本计，重复仅在同一使用者的同一批次内判定，不跨批次、不跨使用者。",
        "",
        "---",
        "",
        "## 一、汇总总览",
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
        f"非 TM **{fmt(overall['non_tm'])} 字（{overall['non_tm_pct']:.1f}%）**。",
        "",
        "```text",
        *bars_of(overall),
        "```",
        "",
        "```mermaid",
        "pie showData",
        "    title 汇总字数构成：TM 匹配 / 文档内重复 / 跨文档重复 / AI 翻译",
    ]
    for c in CATEGORIES:
        if overall[c] > 0:
            lines.append(f'    "{LABELS[c]}" : {overall[c]}')
    lines += ["```", "", "---", "", "## 二、按提交者 / 批次统计", "",
              "| 提交者 | 批次 | 生成时间 | 文档数 | 总字数 | TM 匹配 | 文档内重复 | 跨文档重复 | AI 翻译（净） | TM 占比 | 重复占比合计 | AI 占比 |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v in batch_rows:
        s = v["stats"]
        dup_pct = s["intra_pct"] + s["cross_pct"]
        lines.append(
            f"| {v['submitter']} | `{v['batch_id']}` | {v['generated_at']} | {v['document_count']} | "
            f"{fmt(s['total'])} 字 | {fmt(s['tm'])} 字 | {fmt(s['intra'])} 字 | {fmt(s['cross'])} 字 | "
            f"{fmt(s['ai'])} 字 | {s['tm_pct']:.1f}% | {dup_pct:.1f}% | {s['ai_pct']:.1f}% |"
        )
    lines += ["", "---", "", "## 三、按文档明细", "",
              "| 提交者 | 批次 | 文档 | 总字数 | TM 匹配 | 文档内重复 | 跨文档重复 | AI 翻译（净） | TM 占比 | 文档内重复占比 | 跨文档重复占比 | AI 占比 |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for sub, batch, doc, s in doc_rows:
        lines.append(
            f"| {sub} | `{batch}` | {doc} | {fmt(s['total'])} 字 | {fmt(s['tm'])} 字 | "
            f"{fmt(s['intra'])} 字 | {fmt(s['cross'])} 字 | {fmt(s['ai'])} 字 | "
            f"{s['tm_pct']:.1f}% | {s['intra_pct']:.1f}% | {s['cross_pct']:.1f}% | {s['ai_pct']:.1f}% |"
        )
    lines += ["", "---", "",
              "> 本报告由 document-translation 的人工汇总脚本生成；TM 匹配口径由 Dify 知识库维护。", ""]

    payload = {
        "schema": "document-translation.stats-aggregate/v1",
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "batch_count": len(records),
        "submitter_count": len(submitters),
        "document_count": len(doc_rows),
        "overall": overall,
        "submitters": [{"submitter": v["submitter"], "batch_id": v["batch_id"],
                        "generated_at": v["generated_at"], "document_count": v["document_count"],
                        "stats": v["stats"]} for v in batch_rows],
        "documents": [{"submitter": sub, "batch_id": batch, "document": doc, "stats": s}
                      for sub, batch, doc, s in doc_rows],
    }
    return "\n".join(lines), payload


def main(argv=None):
    ap = argparse.ArgumentParser(description="合并多份翻译统计 JSON 生成汇总报告")
    ap.add_argument("inputs", nargs="+", help="*_统计.json 文件或包含它的目录")
    ap.add_argument("-o", "--output", required=True, help="汇总 Markdown 输出路径")
    ap.add_argument("--out-json", default="", help="汇总 JSON 输出路径（可选）")
    args = ap.parse_args(argv)

    records = collect_json(args.inputs)
    if not records:
        print("ERROR: 未找到有效的 document-translation.stats/v1 统计 JSON", file=sys.stderr)
        return 2
    now = datetime.datetime.now()
    report, payload = build_report(records, now)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(report)
    print("OK: %s batches -> %s" % (len(records), args.output))
    if args.out_json:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_json)), exist_ok=True)
        with open(args.out_json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("OK: aggregate JSON -> %s" % args.out_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
