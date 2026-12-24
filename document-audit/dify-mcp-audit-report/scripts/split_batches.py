# -*- coding: utf-8 -*-
"""PDF 文本切批（参数化）。
用法: python split_batches.py --text <全文.txt> --outdir <batches目录> [--max 2400]
"""
import re, os, argparse

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", required=True, help="带 ===== PAGE N ===== 标记的文本")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--max", type=int, default=2400)
    args = ap.parse_args()

    t = open(args.text, encoding="utf-8").read()
    parts = re.split(r"(===== PAGE \d+ =====)", t)
    pages = [(parts[i].strip(), parts[i+1].strip()) for i in range(1, len(parts), 2)]
    batches, cur, n = [], [], 0
    for marker, body in pages:
        seg = f"{marker}\n{body}"
        if n + len(seg) > args.max and cur:
            batches.append(cur); cur, n = [], 0
        cur.append(seg); n += len(seg)
    if cur: batches.append(cur)

    os.makedirs(args.outdir, exist_ok=True)
    for i, b in enumerate(batches, 1):
        txt = "\n\n".join(b)
        open(os.path.join(args.outdir, f"batch_{i:02d}.txt"), "w", encoding="utf-8").write(txt)
    print(f"{len(pages)} pages -> {len(batches)} batches in {args.outdir}")

if __name__ == "__main__":
    main()
