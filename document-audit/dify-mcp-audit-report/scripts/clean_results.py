# -*- coding: utf-8 -*-
"""清洗 MCP 输出（参数化）。
用法: python clean_results.py --src <结果.jsonl> --out <清洗.txt>
- 有 </think> 取最后一个之后的结论（思维链常只有闭标签）
- 去回显的 prompt 前缀、去引导套话
- 打印 含think数/回显数 作为提示词生效信号
"""
import json, re, os, argparse

def clean(ans):
    if "</think>" in ans:
        ans = ans.rsplit("</think>", 1)[1]
    ans = re.sub(r"<think>.*?</think>", "", ans, flags=re.S)
    ans = re.sub(r"<think>.*$", "", ans, flags=re.S)
    lines = ans.splitlines()
    while lines and (not lines[0].strip()
        or lines[0].strip().startswith(("审核以下", "我来审核", "我将对", "我仔细审核", "审核 PAGE"))):
        lines.pop(0)
    return "\n".join(lines).strip()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    rows = [json.loads(l) for l in open(args.src, encoding="utf-8") if l.strip()]
    rows.sort(key=lambda x: x["batch"])
    think = sum(1 for r in rows if "</think>" in r["answer"])
    echo = sum(1 for r in rows if r["answer"].lstrip().startswith(("审核以下", "我来审核", "我将对")))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for r in rows:
            c = clean(r["answer"])
            f.write(f"\n===== BATCH {r['batch']} (clean {len(c)}c / raw {len(r['answer'])}c) =====\n{c}\n")
    print(f"cleaned {len(rows)} batches -> {args.out}")
    print(f"signal: 含</think>={think}/{len(rows)}, 回显prompt={echo}/{len(rows)} (生效时应接近0)")

if __name__ == "__main__":
    main()
