# -*- coding: utf-8 -*-
"""噪声率漏斗统计（借鉴平台方案 B3）：让"哪类误报最多"可量化，指导回灌优先级。

吃审核流水线各门禁的产物，输出一条漏斗：
  原始候选问题行 → 清洗后 → guard 隔离 → strict 未命中 → 最终问题数
并给出 noise_rate = (隔离 + strict未命中) / 原始候选，以及隔离原因 top 榜。

输入全部可选，缺哪个就跳过那一段（容忍不同审核模式 A/B/C 的产物差异）：
  --result    原始 Dify 结果 jsonl（clean_results.py 的输入）
  --clean     clean_results.py 输出 jsonl
  --quarantine guard_output.py 的 .quarantine.jsonl
  --strict    collect_strict.py 输出 txt（读首行统计数字）
  --report    最终报告 md（数问题表行数，作为最终问题数）
  --out       统计输出 md（默认打印 stdout）

示例:
  python noise_stats.py --result .tmp/x_result.jsonl --clean .tmp/x_clean.jsonl \
      --quarantine .tmp/x_clean.jsonl.quarantine.jsonl --strict .tmp/x_strict_hits.txt \
      --report 审核报告/x.md --out .tmp/x_noise.md
"""
import argparse
import io
import json
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding='utf-8')

QRE = re.compile(r'^\s*[\[【]?\s*(严重|重要|一般|S\d|M\d|L\d)')


def count_result_lines(path):
    """原始结果 jsonl 里的问题行数（每个 answer 里以级别/编号开头的行）。"""
    if not path or not os.path.exists(path):
        return None
    n = 0
    with io.open(path, encoding='utf-8') as f:
        for ln in f:
            if not ln.strip():
                continue
            try:
                ans = json.loads(ln).get('answer', '')
            except Exception:
                continue
            if '</think>' in ans:
                ans = ans.rsplit('</think>', 1)[1]
            for s in ans.splitlines():
                s = s.strip()
                if QRE.match(s) or (s.startswith('[') and ('｜' in s or '|' in s)):
                    n += 1
    return n


def count_clean_text(path):
    """兼容 clean 的两种产物格式，数与 result 同口径的"问题行"：
    (a) clean_results.py 默认输出：带 ===== BATCH N ===== 的纯文本（跳过分隔行）；
    (b) 流水线中间产物 clean_rows.jsonl：每行 {"batch":..., "answer":...} 的按批 JSONL。
    历史 bug（v3.3.1~v3.3.9）：只认 (a)，传 (b) 时逐行读成 JSON 结构行 → 清洗后问题行恒为 0，漏斗倒挂。
    探测首行是否以 { 开头自动分流，两种格式均走同一"问题行"判据。"""
    if not path or not os.path.exists(path):
        return None
    with io.open(path, encoding='utf-8') as f:
        first = f.readline().strip()
    if first.startswith('{'):
        return count_result_lines(path)  # 按批 JSONL：逐 answer 数问题行，与 result 同口径
    n = 0
    with io.open(path, encoding='utf-8') as f:
        for ln in f:
            s = ln.strip()
            if not s or s.startswith('====='):
                continue
            if QRE.match(s) or re.match(r'^\[[^\]]+\]\s*(严重|重要|一般|待裁定)｜', s):
                n += 1
    return n


def quarantine_reasons(path):
    if not path or not os.path.exists(path):
        return None, Counter()
    n, why = 0, Counter()
    with io.open(path, encoding='utf-8') as f:
        for ln in f:
            if not ln.strip():
                continue
            n += 1
            try:
                d = json.loads(ln)
            except Exception:
                continue
            w = d.get('why', '未标注')
            # 归一化原因：取冒号前的主类，避免每条形各不相同
            key = re.split(r'[：:]', str(w), maxsplit=1)[0].strip() or '未标注'
            why[key] += 1
    return n, why


def strict_counts(path):
    """从 collect_strict 首行解析 命中/未命中/视觉类/文本类。"""
    if not path or not os.path.exists(path):
        return None
    with io.open(path, encoding='utf-8') as f:
        first = f.readline()
    hit = re.search(r'命中\s*(\d+)', first)
    miss = re.search(r'未命中\s*(\d+)', first)
    vis = re.search(r'视觉类\s*(\d+)', first)
    txt = re.search(r'文本类丢弃\s*(\d+)', first)
    return {
        'hit': int(hit.group(1)) if hit else None,
        'miss': int(miss.group(1)) if miss else None,
        'visual': int(vis.group(1)) if vis else None,
        'textual': int(txt.group(1)) if txt else None,
    }


def report_issue_count(path):
    """最终报告 md 的问题表行数（三级标题'问题清单'后、首列级别/编号的行）。"""
    if not path or not os.path.exists(path):
        return None
    text = io.open(path, encoding='utf-8').read()
    # 取"三、问题清单"到下一个"## "/结尾之间
    m = re.search(r'^#{1,4}\s*[三四]、?\s*问题清单\s*$', text, re.M)
    seg = text[m.end():] if m else text
    n = 0
    for ln in seg.splitlines():
        if not ln.strip().startswith('|'):
            if n and ln.strip().startswith('## '):
                break
            continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if cells and QRE.match(cells[0]):
            n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description='噪声率漏斗统计')
    ap.add_argument('--result')
    ap.add_argument('--clean')
    ap.add_argument('--quarantine')
    ap.add_argument('--strict')
    ap.add_argument('--report')
    ap.add_argument('--out')
    a = ap.parse_args()

    raw = count_result_lines(a.result)
    clean = count_clean_text(a.clean)
    qn, reasons = quarantine_reasons(a.quarantine)
    st = strict_counts(a.strict)
    final = report_issue_count(a.report)

    # 漏斗各段；None 表示无产物
    funnel = [('原始候选问题行', raw), ('清洗后问题行', clean)]
    if qn is not None:
        funnel.append(('guard 隔离', qn))
    if st:
        funnel.append(('strict 命中', st['hit']))
        if st['visual']:
            funnel.append(('其中疑似视觉类(转渲染)', st['visual']))
    funnel.append(('最终报告问题数', final))

    # 只有隔离/strict 至少有一份产物才算噪声率；两者都缺时不能当"0% 噪声"（误导）
    has_drop_data = (qn is not None) or (st is not None)
    dropped = 0
    if qn:
        dropped += qn
    if st and st['miss']:
        dropped += st['miss']
    base = raw or clean or 0
    noise_rate = (round(dropped / base, 4) if (base and has_drop_data) else None)

    out = ['# 噪声率漏斗（本轮审核）', '']
    out.append('| 阶段 | 条数 |')
    out.append('|---|---|')
    for name, v in funnel:
        out.append('| %s | %s |' % (name, v if v is not None else '—'))
    out.append('')
    if noise_rate is not None:
        out.append('**噪声率 = (guard隔离 + strict未命中) / 原始候选 = %d / %d = %.1f%%**'
                   % (dropped, base, noise_rate * 100))
    elif not has_drop_data:
        out.append('**噪声率：不可算**（缺 guard 隔离 / strict 产物，不能当 0%）')
    else:
        out.append('**噪声率：不可算**（缺原始候选数）')
    out.append('')
    if reasons:
        out.append('## guard 隔离原因 top（指导回灌优先级）')
        out.append('')
        out.append('| 原因类 | 条数 |')
        out.append('|---|---|')
        for k, v in reasons.most_common():
            out.append('| %s | %d |' % (k, v))
        out.append('')
    out.append('> 噪声率高说明 MCP 初筛误报多：优先把 top 原因类回灌进 false_positive_baseline.md。')
    out.append('> 本统计只量"被门禁删掉的候选"，不量"漏检"——漏检靠人工批注回流（feedback.py）。')

    report = '\n'.join(out) + '\n'
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        io.open(a.out, 'w', encoding='utf-8').write(report)
        print('-> %s' % a.out)
    print(report)


if __name__ == '__main__':
    main()
