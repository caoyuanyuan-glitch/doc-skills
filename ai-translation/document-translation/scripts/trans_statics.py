# -*- coding: utf-8 -*-
"""翻译统计报告生成器（HTML 表格 + 机器可读 JSON）。

在 document-translation 翻译流程中，用带 tm_match 字段的 pairs JSON 调 MCP，
得到每段的 source / target / tm_match，再交给本脚本生成 HTML 统计报告。

输出位置：<工作区根>/TransStatics/<报告名>.html 与 <报告名>_统计.json
  - 工作区约定：<工作区根>/Source 放原文件、<工作区根>/Target 放译文、<工作区根>/TransStatics 放统计报告。
  - 可由 --workspace-dir 指定工作区根，或由 --source-dir 指向 Source 目录自动推导同级 TransStatics；
    不写死任何本机绝对路径。
  - 单文件 <stem>_统计报告.html
  - 多文档 批量翻译统计报告_<YYYYMMDD_HHMMSS>.html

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
  python scripts/trans_statics.py --init-workspace "D:/docs/原文件.docx"
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stat_html as sh

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")
_WORD = re.compile(r"[A-Za-z0-9]+(?:['_-][A-Za-z0-9]+)*")

CATEGORIES = sh.CATEGORIES
LABELS = sh.LABELS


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


def build_html_report(docs: list[tuple[str, list[dict]]], name: str, now: datetime.datetime,
                      submitter: str = "") -> str:
    multi = len(docs) > 1
    overall = stat_of([p for _, pairs in docs for p in pairs])
    per = [(doc, stat_of(pairs)) for doc, pairs in docs]
    meta = [
        f"生成时间：{now:%Y-%m-%d %H:%M:%S}　|　统计对象：{name}　|　文档数：{len(docs)}"
        + (f"　|　提交者：{submitter}" if submitter else ""),
        "统计口径：按源文本计字数（中文逐字计 1，英文单词/数字串计 1，空白与标点不计）；"
        "四类互斥且合计等于总字数，判定优先级为 TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译（净）。",
        "TM 匹配来自 Dify 侧标注的 100% 记忆库命中；重复按源文本规范化后完全相同判定，仅统计本批次内重复。",
    ]
    note = (
        f"两分法对照：TM 匹配 <b>{sh.fmt(overall['tm'])} 字（{overall['tm_pct']:.1f}%）</b>；"
        f"非 TM（AI 翻译 + 两类重复）<b>{sh.fmt(overall['non_tm'])} 字（{overall['non_tm_pct']:.1f}%）</b>。"
    )
    body = [
        '<div class="card">',
        "<h2>一、总览（本次翻译合计）</h2>",
        sh.kpi_cards(overall),
        sh.overview_table(overall),
        sh.charts_block(overall),
        "</div>",
    ]

    if multi:
        rows = []
        for doc, s in per:
            tds = [f'<td>{sh.esc(doc)}</td>', f'<td class="num">{sh.fmt(s["total"])}</td>']
            for c in CATEGORIES:
                tds.append(f'<td class="num">{sh.fmt(s[c])}</td>')
            for c in CATEGORIES:
                tds.append(f'<td class="num">{s[c + "_pct"]:.1f}%</td>')
            rows.append("<tr>" + "".join(tds) + "</tr>")
        head = (
            '<th>文档</th><th class="num">总字数</th>'
            + "".join(f'<th class="num"><span class="tag" style="background:{sh.COLORS[c]}"></span>{sh.LABELS[c]}</th>' for c in CATEGORIES)
            + "".join(f'<th class="num">{sh.LABELS[c]}占比</th>' for c in CATEGORIES)
        )
        body += [
            '<div class="card">',
            "<h2>二、按文档分别统计</h2>",
            '<div class="scroll"><table><thead><tr>' + head + '</tr></thead><tbody>' + "".join(rows) + "</tbody></table></div>",
        ]
        for doc, s in per:
            body += [
                f'<h3>{sh.esc(doc)}（共 {sh.fmt(s["total"])} 字）</h3>',
                sh.bars_html(s),
            ]
        body.append("</div>")
    else:
        doc, s = per[0]
        body += [
            '<div class="card">',
            "<h2>二、单文档明细</h2>",
            f'<p>文档：<b>{sh.esc(doc)}</b>　|　段落数：{s["segments"]}　|　总字数：{sh.fmt(s["total"])} 字</p>',
            sh.overview_table(s, has_total=False),
            "</div>",
        ]

    footer = "本报告由 document-translation 的统计模块自动生成；TM 匹配口径由 Dify 知识库维护，如需调整术语或记忆库，请联系知识库维护人。"
    return sh.render_page("翻译统计报告", meta, note, "\n".join(body), footer)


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


def ensure_workspace(source_file_path: str, workspace_name: str = "翻译工作区") -> dict:
    """在原文件所在目录下创建工作区：翻译工作区/{Source,Target,TransStatics}。

    - 传入原文件路径或其所在目录均可；不移动、不删除原文件。
    - 新建目录名严格以 Source、Target、TransStatics 为准；
      若已存在小写 source 等大小写变体则复用原名，不重复创建同名目录。
    """
    p = os.path.abspath(source_file_path)
    base = p if os.path.isdir(p) else os.path.dirname(p)
    root = os.path.join(base, workspace_name)
    os.makedirs(root, exist_ok=True)
    existing = {name.lower(): name for name in os.listdir(root)
                if os.path.isdir(os.path.join(root, name))}
    dirs = {
        "root": root,
        "source": os.path.join(root, existing.get("source", "Source")),
        "target": os.path.join(root, existing.get("target", "Target")),
        "statics": os.path.join(root, existing.get("transstatics", "TransStatics")),
    }
    for k in ("source", "target", "statics"):
        os.makedirs(dirs[k], exist_ok=True)
    return dirs


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 HTML 翻译统计报告与统计 JSON")
    ap.add_argument("input", nargs="?", default="", help="pairs JSON 路径（含 tm_match 字段）")
    ap.add_argument("--init-workspace", default="", help="传入原文件路径或目录，创建 翻译工作区/{Source,Target,TransStatics} 并打印路径")
    ap.add_argument("--workspace-dir", default="", help="工作区根目录（其下 Source / Target / TransStatics 并列）")
    ap.add_argument("--source-dir", default="", help="Source 目录（自动推导同级 TransStatics）；兼容旧用法")
    ap.add_argument("--stat-dir", default="", help="直接指定统计报告输出目录（最高优先级）")
    ap.add_argument("--name", default="", help="报告名（不含 .html）；默认按输入文件/文档名生成")
    ap.add_argument("--submitter", default="", help="提交者标识（用于人工汇总 / 服务端统计）")
    ap.add_argument("--batch-id", default="", help="批次号（用于人工汇总 / 服务端统计）")
    ap.add_argument("--stats-json", default="", help="统计 JSON 输出路径；默认与报告同目录同名 _统计.json")
    args = ap.parse_args(argv)

    if args.init_workspace:
        dirs = ensure_workspace(args.init_workspace)
        for k in ("root", "source", "target", "statics"):
            print("%s= %s" % (k.upper(), dirs[k]))
        return 0
    if not args.input:
        ap.error("需要 pairs JSON 输入，或使用 --init-workspace <原文件路径>")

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

    out = os.path.join(stat_dir, stem + ".html")
    report = build_html_report(docs, stem, now, args.submitter)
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
