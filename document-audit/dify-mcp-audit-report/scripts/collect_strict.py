# -*- coding: utf-8 -*-
"""严格引文门禁：问题行第一个引号内【整条引文】归一化后必须逐字在全文命中。

比前12/16字判据更严：能抓出"开头真、中间插入虚构标记/旧版本改写"的条目
（如原文 `the container` 被写成 `**【^】**container`）。

用法:
  python collect_strict.py --text <全文.txt> --result <结果.jsonl> [--out <命中清单.txt>]
  或: python collect_strict.py --dir <工作目录> --tag <tag>
      （读 <dir>/<tag>_text.txt 与 <dir>/<tag>_result.jsonl，写 <dir>/<tag>_strict_hits.txt）

命中项写进 --out（默认打印到 stdout 供人工逐条语义复核）；未命中项即串入/虚构，丢弃。

未命中项中的「疑似视觉类」（图标/字体/边框/分页/图内文字等天然无可引用连续原文）单独标出：
这类不是虚构，而是走了不适配的门禁——提示人工转渲染核实出口，不直接丢弃（v3.3.0，借鉴平台 A3 批判自查1）。
"""
import json, re, os, sys, argparse
sys.stdout.reconfigure(encoding='utf-8')

# 视觉/版式类疑点关键词：这类问题天然没有可逐字引用的连续原文，
# 引文命中门禁对它们不适用，未命中不等于虚构。
VISUAL_HINT = re.compile(
    r'图标|icon|字体|font|边框|border|分页|page break|布局|layout|位置不当|'
    r'图内|in the figure|in the image|截图|screenshot|对齐|align|间距|spacing|'
    r'颜色|color|colour|加粗|bold|下划线|underline|高亮|highlight',
    re.I)


def norm(s):
    s = (s.replace("\u201c", '"').replace("\u201d", '"')
          .replace("\u2018", "'").replace("\u2019", "'")
          .replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-")
          .replace("\u00a0", " ").replace("**", ""))
    return re.sub(r"\s+", "", s)


def collect(text_path, result_path, out_path=None):
    full = norm(open(text_path, encoding="utf-8").read())
    rows = [json.loads(l) for l in open(result_path, encoding="utf-8") if l.strip()]
    qre = re.compile(r'"([^"]{6,})"')
    hits, misses = [], []
    seen = set()
    for r in rows:
        ans = r["answer"]
        if "</think>" in ans:
            ans = ans.rsplit("</think>", 1)[1]
        ans = re.sub(r"<think>.*?</think>|<think>.*$", "", ans, flags=re.S)
        for ln in ans.splitlines():
            s = ln.strip()
            if not (s.startswith("[") and ("｜" in s or "|" in s)):
                continue
            m = qre.search(s)
            if not m:
                continue
            q = m.group(1)
            nq = norm(q)
            if nq in seen:
                continue
            seen.add(nq)
            (hits if nq in full else misses).append((r.get("batch", "?"), q, s))
    # 未命中里分流：疑似视觉类（无连续原文可引）单独标，供人工转渲染核实，不直接判虚构
    visual = [m for m in misses if VISUAL_HINT.search(m[2])]
    textual = [m for m in misses if m not in visual]
    lines = [f"=== 整条逐字命中 {len(hits)} / 未命中 {len(misses)}"
             f"（疑似视觉类 {len(visual)} → 转渲染核实 / 文本类丢弃 {len(textual)}）==="]
    for b, q, s in hits:
        lines.append(f"[batch {b}] 引文: {q}\n  {s}")
    if visual:
        lines.append("")
        lines.append("--- 疑似视觉类未命中（不判虚构，走渲染核实出口）---")
        for b, q, s in visual:
            lines.append(f"[batch {b}] 引文: {q}\n  {s}")
    if textual:
        lines.append("")
        lines.append("--- 文本类未命中（串入/虚构，丢弃）---")
        for b, q, s in textual:
            lines.append(f"[batch {b}] 引文: {q}\n  {s}")
    report = "\n".join(lines) + "\n"
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        open(out_path, "w", encoding="utf-8").write(report)
        print(f"-> {out_path}")
    print(lines[0])
    return len(hits), len(misses)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", help="全文 txt（带 ===== PAGE N ===== 标记）")
    ap.add_argument("--result", help="Dify 结果 jsonl")
    ap.add_argument("--dir", help="工作目录（与 --tag 配合）")
    ap.add_argument("--tag", help="tag（与 --dir 配合）")
    ap.add_argument("--out", help="命中清单输出 txt")
    a = ap.parse_args()
    if a.dir and a.tag:
        text = f"{a.dir.rstrip('/')}/{a.tag}_text.txt"
        result = f"{a.dir.rstrip('/')}/{a.tag}_result.jsonl"
        out = a.out or f"{a.dir.rstrip('/')}/{a.tag}_strict_hits.txt"
    elif a.text and a.result:
        text, result, out = a.text, a.result, a.out
    else:
        ap.error("需 --dir + --tag，或 --text + --result")
    collect(text, result, out)


if __name__ == "__main__":
    main()
