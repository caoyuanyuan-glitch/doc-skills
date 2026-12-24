# -*- coding: utf-8 -*-
"""PDF 批注提取（G2 批注门禁用）——遍历全部 annot、全部 author，绝不按 author 过滤。

为什么需要独立脚本（2026-12-17 事故）：
  audit_1426/annotations.txt 只导出 shaolijuan 的 3 条（全为过程说明），
  Tina/caoyuanyuan 的 24 条人工缺陷批注全部漏掉，G2 批注门禁形同虚设。
  根因是提取时按 author 过滤或只取了一种 annot 来源。本脚本对每个 page 的
  page.annots() 全量遍历，author 取 info['title']，一条不落。

用法:
  python extract_annotations.py --pdf <file.pdf> --out <annots.json> [--txt <annots.txt>]

输出 JSON 字段: page / author / content / anchor / rect / type
  - 同一 author 多条全部保留；不同 author 全部保留。
  - anchor 取与批注矩形相交的文本行（无相交取垂直最近一行），供定位与交叉核对。
"""
import io, json, sys, argparse
import fitz


def extract(pdf_path):
    doc = fitz.open(pdf_path)
    out = []
    for pno, page in enumerate(doc):
        # 文本行缓存：供 anchor 定位
        lines = []
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                txt = "".join(s["text"] for s in ln["spans"])
                if txt.strip():
                    lines.append((fitz.Rect(ln["bbox"]), txt))
        for a in (page.annots() or []):
            c = (a.info.get("content") or "").strip()
            if not c:
                continue
            r = a.rect
            hit = [(lr, t) for lr, t in lines if lr.intersects(r)]
            if not hit:
                cy = (r.y0 + r.y1) / 2
                hit = sorted(lines, key=lambda lt: abs((lt[0].y0 + lt[0].y1) / 2 - cy))[:1]
            anchor = " | ".join(t.strip() for _, t in hit[:3])
            out.append({
                "page": pno + 1,
                "author": a.info.get("title", ""),
                "content": c,
                "anchor": anchor[:500],
                "rect": [round(v, 1) for v in r],
                "type": str(a.type),
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out", required=True, help="JSON 输出路径")
    ap.add_argument("--txt", default=None, help="可选 TXT 输出（pN|TITLE=|CONTENT=）")
    a = ap.parse_args()

    rows = extract(a.pdf)
    io.open(a.out, "w", encoding="utf-8").write(
        json.dumps(rows, ensure_ascii=False, indent=1))

    from collections import Counter
    by_author = Counter(r["author"] for r in rows)
    print("批注总数 %d" % len(rows))
    for k, v in by_author.items():
        print("  author=%r : %d 条" % (k, v))
    print("JSON: %s" % a.out)

    if a.txt:
        with io.open(a.txt, "w", encoding="utf-8") as f:
            for r in rows:
                f.write("p%d\tTITLE=%s\tCONTENT=%s\n" %
                        (r["page"], r["author"], r["content"]))
        print("TXT: %s" % a.txt)


if __name__ == "__main__":
    main()
