# -*- coding: utf-8 -*-
"""MCP 输出硬过滤（门禁）：把「对照基准非法」的问题行隔离出主输出。

背景：Dify 知识库里同时有中文册/历史批注/其他料号，英文文档审核时会被召回转成
"应为 X"的对照基准。实测提示词（SYSTEM + 调用侧）只能压低、不能清零——同一批
重跑仍会漏出「中文版本…15℃~30℃」这类条目。因此在脚本层强制隔离。

用法:
  python guard_output.py --src <结果.jsonl> --batches <批次目录> [--out clean.jsonl] [--mode quarantine|drop]

  默认 quarantine：主输出剔除该行，同时写入 <out 同名>.quarantine.jsonl 供人工复核，
                   避免把"混了外部引用但句内确有语言错误"的真问题一起丢掉。

规则（任一命中即隔离，记录原因）：
  G1 引用外部语料：中文版/知识库/批注/历史报告/其他料号  —— 若该词本身出现在本批原文则不判
  G2 引文不是本批原文的逐字子串（前 12 字归一化匹配）
  G3 用页码定位（本轮口径要求章节名）
"""
import json, re, argparse
from pathlib import Path

EXT_PAT = [
    r"中文版", r"中文册", r"中文说明书", r"知识库", r"批注", r"历史报告",
    r"历史批注", r"锚点", r"另一型号", r"其他型号", r"另一市场", r"其他市场",
    r"joe", r"tina", r"lancymiao", r"shaolijuan",
]
EXT_RE = [re.compile(p) for p in EXT_PAT]
PAGE_RE = re.compile(r"\bp\d{1,3}(\(印刷|·)|印刷 p\d+")
QUOTE_RE = re.compile(r'[｜|]\s*"([^"]{4,})"')


def norm(s):
    s = (s.replace("\u201c", '"').replace("\u201d", '"')
          .replace("\u2018", "'").replace("\u2019", "'"))
    return re.sub(r"\s+", "", s)


def judge(line, seg_norm, seg_raw):
    for p in EXT_RE:
        m = p.search(line)
        # 文档本身含该词（如真有 Knowledge Base 章节）时豁免
        if m and m.group() not in seg_raw:
            return f"G1 引用外部语料「{m.group()}」"
    if PAGE_RE.search(line):
        return "G3 页码定位"
    m = QUOTE_RE.search(line)
    if m:
        q = m.group(1)
        core = norm(q)[:12]
        if len(core) >= 6 and core not in seg_norm:
            return f"G2 引文不在本段「{q[:28]}」"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--batches", required=True)
    ap.add_argument("--out", default=None, help="主输出；省略则只打印")
    ap.add_argument("--mode", choices=["quarantine", "drop"], default="quarantine")
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.src).read_text(encoding="utf-8").splitlines() if l.strip()]
    bdir = Path(args.batches)
    segs = {}
    for f in bdir.glob("batch_*.txt"):
        segs[f.stem.replace("batch_", "")] = f.read_text(encoding="utf-8")

    kept, quarantined = [], []
    for r in rows:
        b = r["batch"]
        seg = segs.get(b, "")
        seg_n, seg_r = norm(seg), seg
        keep, drop = [], []
        for ln in r["answer"].splitlines():
            s = ln.strip()
            if s and s.startswith("[") and ("｜" in s or "|" in s):
                why = judge(s, seg_n, seg_r)
                if why:
                    drop.append({"why": why, "line": s})
                    continue
            keep.append(ln)
        if keep:
            kept.append({"batch": b, "chars": r.get("chars"), "answer": "\n".join(keep)})
        for d in drop:
            quarantined.append({"batch": b, **d})

    total_items = sum(1 for r in rows for ln in r["answer"].splitlines()
                      if ln.strip().startswith("[") and "｜" in ln)
    print(f"输入 {len(rows)} 批 / {total_items} 问题行")
    print(f"隔离 {len(quarantined)} 条 → {'quarantine 文件' if args.mode == 'quarantine' else '直接丢弃'}")
    print(f"保留 {len(kept)} 批 / {total_items - len(quarantined)} 问题行\n")
    for d in quarantined:
        print(f"  [{d['batch']}] {d['why']}")
        print(f"        {d['line'][:100]}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fo:
            for r in kept:
                fo.write(json.dumps(r, ensure_ascii=False) + "\n")
        if args.mode == "quarantine" and quarantined:
            qp = args.out.replace(".jsonl", ".quarantine.jsonl")
            with open(qp, "w", encoding="utf-8") as fo:
                for d in quarantined:
                    fo.write(json.dumps(d, ensure_ascii=False) + "\n")
            print(f"\n-> {args.out}\n-> {qp}")


if __name__ == "__main__":
    main()
