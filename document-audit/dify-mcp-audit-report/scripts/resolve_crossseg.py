# -*- coding: utf-8 -*-
"""跨段一致性待核标记自动裁决（v3.3.5 · 补 v3.3.4 已知缺口）。

背景：SYSTEM 提示词 v4 让 MCP 在本段只有一种写法、但线索提示可能与全文别处不一致时，
在问题行末加 `｜跨段一致性待核` 交上层裁决。SKILL.md 写了"标记不得原样进报告正文"，
但此前无脚本兜底，靠人工去标记，有漏网风险。本脚本补上自动化裁决。

裁决规则（与 SKILL.md 步骤5一致）：
  带标记行 → 取引文（引号内）→ 查 consistency_scan.py 候选：
    - 命中（候选写法在引文中，或引文与候选 context 重叠）→ 去标记、保留整行
    - 未命中（全文扫描无证据）→ 默认删整行（无全文证据）
  不带标记行 → 原样透传，绝不改动。

用法:
  python resolve_crossseg.py --md <报告.md> --consistency <consistency.json> \
      --out <裁决后.md> [--ledger <裁决台账.md>] [--keep-unmatched]

  --keep-unmatched : 未命中时改为"去标记保留"交人工复核（默认删除）。
  --ledger         : 输出裁决台账（保留/删除各条 + 理由），便于回溯。

只处理「三、问题清单」「四、待人工裁定」两节内的表格行；其余段落原样保留。
"""
import argparse
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

MARK = '｜跨段一致性待核'


def norm(s):
    s = re.sub(r'[\s\u3000]+', '', s)
    s = re.sub(r'[^\w\u4e00-\u9fff]', '', s)
    return s.lower()


def candidate_phrases(cand):
    out = []
    for key in ('minor', 'major'):
        val = str(cand.get(key, ''))
        val = re.sub(r'[（(].*?[)）]', '', val)
        val = re.sub(r'\b\d+次\b', '', val)
        if val:
            out.append(val)
    return out


def find_quote(line):
    """取问题行里第一个足够长的引号引文。
    兼容两种位置：模板标准写法在问题列(cells[2])，Also 位置列带引文的写法。
    逐个单元格扫，返回首个 ≥6 字的引号内容。"""
    cells = [c.strip() for c in line.strip().strip('|').split('|')]
    # 问题列优先（标准模板），其次位置列，最后整行兜底
    order = []
    if len(cells) >= 3:
        order.append(cells[2])
    if len(cells) >= 2:
        order.append(cells[1])
    order.append(line)
    for text in order:
        m = re.search(r'[""「]([^""」]{6,})[""」]', text)
        if m:
            return m.group(1)
    return ''


def hits_candidate(quote, cands):
    nq = norm(quote)
    if not nq or len(nq) < 4:
        return False, ''
    for c in cands:
        for phrase in candidate_phrases(c):
            np = norm(phrase)
            if np and len(np) >= 4 and np in nq:
                return True, phrase
        ctx = norm(c.get('context', ''))
        if ctx and len(ctx) >= 8:
            for i in range(0, len(nq) - 7):
                if nq[i:i+8] in ctx:
                    return True, 'context重叠'
    return False, ''


def resolve(md_text, cands, keep_unmatched=False):
    lines = md_text.splitlines()
    clean, ledger = [], []
    in_section = False
    section = ''
    for ln in lines:
        stripped = ln.strip()
        if re.match(r'^#{1,4}\s', stripped):
            in_section = bool(re.search(r'问题清单|待人工裁定', stripped))
            section = stripped.lstrip('# ').strip()
            clean.append(ln)
            continue
        if in_section and stripped.startswith('|') and stripped.count('|') >= 4 and MARK in ln:
            quote = find_quote(ln)
            hit, phrase = hits_candidate(quote, cands)
            if hit:
                clean.append(ln.replace(MARK, ''))
                ledger.append(('保留(去标记)', section, quote[:80], phrase))
            elif keep_unmatched:
                clean.append(ln.replace(MARK, ''))
                ledger.append(('保留(去标记·未命中交人工)', section, quote[:80], ''))
            else:
                ledger.append(('删除(无全文证据)', section, quote[:80], ''))
            continue
        clean.append(ln)
    return '\n'.join(clean) + '\n', ledger


def main():
    ap = argparse.ArgumentParser(description='跨段一致性待核标记自动裁决')
    ap.add_argument('--md', required=True)
    ap.add_argument('--consistency', required=True, help='consistency_scan.py 输出 json')
    ap.add_argument('--out', required=True)
    ap.add_argument('--ledger', help='裁决台账 md（可选）')
    ap.add_argument('--keep-unmatched', action='store_true', help='未命中时去标记保留交人工（默认删整行）')
    a = ap.parse_args()

    md = io.open(a.md, encoding='utf-8').read()
    cands = json.load(io.open(a.consistency, encoding='utf-8')).get('candidates', [])
    out, ledger = resolve(md, cands, a.keep_unmatched)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    io.open(a.out, 'w', encoding='utf-8').write(out)
    kept = sum(1 for x in ledger if x[0].startswith('保留'))
    removed = sum(1 for x in ledger if x[0].startswith('删除'))
    print('裁决完成: 保留(去标记) %d / 删除(无证据) %d -> %s' % (kept, removed, a.out))

    if a.ledger:
        lines = ['# 跨段一致性标记裁决台账', '',
                 '| 处置 | 章节 | 引文 | 命中写法 |', '|---|---|---|---|']
        for sec, quote, phrase, act in [(x[1], x[2], x[3], x[0]) for x in ledger]:
            lines.append('| %s | %s | %s | %s |' % (act, sec, quote, phrase))
        lines += ['', '> 规则：命中一致性候选→去标记保留；未命中→删整行（--keep-unmatched 时改交人工）。']
        io.open(a.ledger, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        print('-> %s' % a.ledger)


if __name__ == '__main__':
    main()
