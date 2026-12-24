# -*- coding: utf-8 -*-
"""全文一致性/体例多写法扫描（v3.3.2 · 补 MCP 初筛盲区）。

背景：MCP 是片段语义初筛，对"同一术语两种写法/词序/单复数/范围写法"这类跨句一致性信号不敏感。
1426 复跑实测 5 条人工意见（术语顺序、泛指冠词、并列逗号、单复数、范围写法）在原文与批次里都存在，
但 MCP 原始 203 输出里一条都没有——不是 skill 门禁误杀，是 MCP 没生成。本脚本不依赖 MCP，
直接对全文做多写法扫描，产出**候选**，必须再过 SKILL.md 步骤5 全套门禁（尤其体例基准：多数即基准、只报少数）。

设计纪律（2026-12-22 实跑后收缩）：
- 只报"少数写法"，多数写法是体例基准——这是防过度上报的核心铁律。
- **只做两类高置信文档内一致性**：词序颠倒(A and B / B and A)、范围写法(A~B / A to B)。
- **单复数扫描已废**：实测 1426 裸词版 85 条候选全噪声；短语版 14 条也多是正常语境单复数
  （the controls 复数指多个控件、flow cells 复数指多个流动池），纯形态学无法区分"语境单复数"
  与"体例不一致"。单复数/冠词/逗号这类人工体例偏好，只能靠知识库规则 + 人工判定，脚本不碰。
- **能力边界**：本脚本只补"文档内两种写法并存"的真一致性；补不了"人工偏好某写法但文档里只有一种"
  （如 1426 批注 #2：文档只有 `qualified and trained`，人工要求统一成 `trained and qualified`）——
  这类不在文档内，必须靠知识库/提示词。不要拿本脚本的 0 命中说"一致性没问题"。
- 输出是候选清单，不是问题清单；每条带原文上下文、出现次数、多数/少数判定、所在页。
  位置需人工按真实章节名填写（脚本不猜章节名，避免自造）。

用法:
  python consistency_scan.py --text <全文.txt> --out <候选.json> [--min-hit 2]
  （--text 是带 ===== PAGE N ===== 标记的全文，与 collect_strict 同一份）
"""
import argparse
import io
import json
import os
import re
import sys
from collections import defaultdict

sys.stdout.reconfigure(encoding='utf-8')

PAGE_RE = re.compile(r'^===== PAGE (\d+) =====\s*$', re.M)
WORD = re.compile(r'[A-Za-z][A-Za-z0-9-]*')


def page_of(offsets, pos):
    """给定字符位置，返回所在 PDF 物理页（仅作人工定位参考，报告里不得写页码）。"""
    page = 1
    for off, pno in offsets:
        if off > pos:
            break
        page = pno
    return page


def scan_word_order(text, offsets):
    """词序颠倒：A and B 与 B and A 同时出现（A/B 为实词，长度≥3）。"""
    pat = re.compile(r'\b([A-Za-z][A-Za-z]{2,})\s+and\s+([A-Za-z][A-Za-z]{2,})\b')
    pairs = defaultdict(list)
    for m in pat.finditer(text):
        a, b = m.group(1).lower(), m.group(2).lower()
        key = tuple(sorted((a, b)))
        if a != b:
            pairs[key].append((a, b, m.start()))
    out = []
    for (a, b), occ in pairs.items():
        orders = defaultdict(list)
        for x, y, pos in occ:
            orders[(x, y)].append(pos)
        if len(orders) < 2:
            continue
        total = sum(len(v) for v in orders.values())
        if total < 2:
            continue
        majority = max(orders.items(), key=lambda kv: len(kv[1]))
        tie = len(majority[1]) == sum(len(v) for v in orders.values()) / len(orders)
        for order, poses in orders.items():
            if order == majority[0]:
                continue
            major_desc = ('无多数基准·另一写法%d次' % len(majority[1]) if tie
                          else '%s and %s (%d次)' % (majority[0][0], majority[0][1], len(majority[1])))
            out.append({'type': '词序颠倒', 'minor': '%s and %s' % order,
                        'major': major_desc,
                        'minor_count': len(poses), 'total': total,
                        'pages': sorted(set(page_of(offsets, p) for p in poses)),
                        'context': text[max(0, poses[0] - 60):poses[0] + 90].replace('\n', ' ')})
    return out


def scan_plural(text, offsets):
    """单复数混用：同一「修饰词+名词」短语单复数并存（如 sample type/types）。

    只扫二元短语，绝不扫裸词——裸词单复数（device/devices、insert/inserts）随语境变化，
    2026-12-22 实测裸词版 85 条候选全是噪声，已废。
    """
    pat = re.compile(r'\b([A-Za-z][A-Za-z]{2,})\s+([A-Za-z][A-Za-z]{2,}?)(s)?\b')
    forms = defaultdict(list)
    for m in pat.finditer(text):
        modifier, noun = m.group(1).lower(), m.group(2).lower()
        if noun.endswith('s'):
            continue
        key = (modifier, noun)
        forms[key].append((bool(m.group(3)), m.start()))
    out = []
    for (modifier, noun), occ in forms.items():
        singular = [p for is_plural, p in occ if not is_plural]
        plural = [p for is_plural, p in occ if is_plural]
        if not singular or not plural:
            continue
        total = len(singular) + len(plural)
        if total < 3:
            continue
        maj, mini, mini_label = ((plural, singular, '单数') if len(plural) >= len(singular)
                                 else (singular, plural, '复数'))
        out.append({'type': '单复数混用',
                    'minor': '%s %s%s (%s, %d次)' % (modifier, noun, 's' if mini_label == '复数' else '', mini_label, len(mini)),
                    'major': '%s %s%s (%d次)' % (modifier, noun, 's' if mini_label == '单数' else '', len(maj)),
                    'minor_count': len(mini), 'total': total,
                    'pages': sorted(set(page_of(offsets, p) for p in mini)),
                    'context': text[max(0, mini[0] - 60):mini[0] + 90].replace('\n', ' ')})
    return out


def scan_range(text, offsets):
    """范围写法混用：A~B 与 A to B 同时出现（数值范围）。"""
    tilde = re.compile(r'\b(\d+(?:\.\d+)?)\s*[%℃]?\s*~\s*(\d+(?:\.\d+)?)\s*[%℃]?')
    to = re.compile(r'\b(\d+(?:\.\d+)?)\s*[%℃]?\s+to\s+(\d+(?:\.\d+)?)\s*[%℃]?', re.I)
    a = defaultdict(list)
    b = defaultdict(list)
    for m in tilde.finditer(text):
        a[tuple(m.groups())].append(m.start())
    for m in to.finditer(text):
        b[tuple(m.groups())].append(m.start())
    out = []
    for key in set(a) & set(b):
        total = len(a[key]) + len(b[key])
        if total < 2:
            continue
        maj, minr = (a, b) if len(a[key]) >= len(b[key]) else (b, a)
        out.append({'type': '范围写法混用', 'minor': '%s to %s (%d次)' % (key[0], key[1], len(minr[key])),
                    'major': '%s~%s (%d次)' % (key[0], key[1], len(maj[key])),
                    'minor_count': len(minr[key]), 'total': total,
                    'pages': sorted(set(page_of(offsets, p) for p in minr[key])),
                    'context': text[max(0, minr[key][0] - 60):minr[key][0] + 90].replace('\n', ' ')})
    return out


def main():
    ap = argparse.ArgumentParser(description='全文一致性/体例多写法扫描（候选，须再过门禁）')
    ap.add_argument('--text', required=True, help='带 ===== PAGE N ===== 标记的全文 txt')
    ap.add_argument('--out', required=True, help='候选清单 json')
    ap.add_argument('--min-hit', type=int, default=2, help='少数写法最少出现次数（默认2，1次属偶发不报）')
    a = ap.parse_args()

    text = io.open(a.text, encoding='utf-8').read()
    offsets = [(m.start(), int(m.group(1))) for m in PAGE_RE.finditer(text)]
    out = []
    # 只跑词序与范围写法两类高置信检测；单复数已废（噪声不可控，见文件头设计纪律）
    for fn in (scan_word_order, scan_range):
        out.extend(fn(text, offsets))
    # 词序颠倒：两种写法并存本身就是强信号，各1次也报（无多数基准时人工判）。
    # 范围写法：少数写法需达 min-hit，避免偶发一次就报。
    out = [x for x in out if x['type'] == '词序颠倒' or x['minor_count'] >= a.min_hit]
    out.sort(key=lambda x: (-x['minor_count'], x['type']))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    io.open(a.out, 'w', encoding='utf-8').write(
        json.dumps({'count': len(out), 'candidates': out}, ensure_ascii=False, indent=2))
    print('一致性候选 %d 条 -> %s' % (len(out), a.out))
    for x in out[:20]:
        print('  [%s] 少数 %s / 多数 %s (页%s)' %
              (x['type'], x['minor'], x['major'], x['pages']))


if __name__ == '__main__':
    main()
