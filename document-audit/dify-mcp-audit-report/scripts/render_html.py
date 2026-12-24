# -*- coding: utf-8 -*-
"""把审核报告 md（三列问题表 + 结构化框架）转成卡片式 HTML，便于定位与复制修改。

用法:
  python render_html.py --md <报告.md> --out <报告.html> [--title <标题>]
  python render_html.py --fragments <卡片片段.txt> --out <报告.html>   # Dify 模式C输出

- 从 md 的「三、问题清单」三列表解析：级别|位置|问题→建议
- 自动拆出原文（引号内）、问题、建议（→ 后），渲染成 before/after
- 位置应是真实章节名（章>节>小节），不得有页码
- **v2.6**：补回「一、审核维度与问题分布」「二、审核口径」两节渲染。
  旧版 render() 只输出 meta + 问题清单 + 待裁定，导致 md 合规但 HTML 丢节
  （2026-12-17 同事 v2.4 外发版即由此丢 7 项模板强制内容）。
  badge 改为渲染级别名（严重/重要/一般）而非编号。
  **v3.1.0**：①「审核依据」从一大段流水术语改为一句话 + SVG 流程图，数字随报告算；
  ②「待人工裁定」从大段文字改为与问题清单同款卡片（位置/原文/问题/修改前后），
  编号 H01…；读 md 待裁定 3 列（事项|位置|说明），说明列按 → 拆三段。
"""
import re, os, html, argparse, io

CSS = """
* { box-sizing: border-box; }
:root { --ink:#1f2937; --muted:#667085; --line:#dfe5ef; --panel:#fff; --hero1:#153f70; --hero2:#2f76c9; --serious:#f59e0b; --general:#6b7280; --critical:#dc2626; }
body { font-family:'Microsoft YaHei',Arial,sans-serif; margin:0; padding:28px; background:radial-gradient(circle at top left,#f8fbff 0,#edf2f8 45%,#e6edf6 100%); color:var(--ink); }
.container { max-width:1120px; margin:0 auto; background:var(--panel); padding:0 0 32px; box-shadow:0 18px 50px rgba(18,39,69,.12); border-radius:24px; overflow:hidden; }
.hero { padding:34px 40px 42px; background:linear-gradient(135deg,var(--hero1),var(--hero2)); color:#fff; }
.hero h1 { margin:0 0 8px; font-size:28px; }
.hero p { margin:0; color:rgba(255,255,255,.86); line-height:1.7; }
.section { padding:0 40px; }
h2 { color:#143b68; margin:28px 0 14px; font-size:20px; }
h3 { color:#143b68; margin:20px 0 10px; font-size:15px; }
.meta { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:-24px 40px 0; padding:14px; background:rgba(255,255,255,.96); border:1px solid #d8e4f2; border-radius:20px; box-shadow:0 14px 36px rgba(18,39,69,.12); }
.meta-card { background:linear-gradient(180deg,#fff,#f8fbff); border:1px solid #e2eaf5; border-radius:14px; padding:13px 15px; }
.meta-label { font-size:12px; color:var(--muted); margin-bottom:5px; }
.meta-value { font-weight:700; line-height:1.5; font-size:13px; }
.callout { border:1px solid #cfe0f5; border-radius:14px; padding:13px 17px; background:linear-gradient(180deg,#f8fbff,#f1f6fc); line-height:1.75; color:#2a4365; font-size:13px; margin:16px 0; }
.summary-grid { display:grid; grid-template-columns:repeat(5,1fr); gap:12px; margin:14px 0 6px; }
.summary-card { border:1px solid #e2eaf5; border-radius:14px; padding:14px 16px; background:linear-gradient(180deg,#fff,#f8fbff); }
.summary-card .num { font-size:24px; font-weight:700; line-height:1.25; color:#334155; word-break:break-all; }
.summary-card .label { font-size:12px; color:var(--muted); margin-top:4px; }
.card-critical .num { color:#b91c1c; } .card-serious .num { color:#b45309; }
.card-general .num { color:#334155; } .card-dim .num { color:#6b7280; }
.card-lang .num { font-size:16px; color:#143b68; }
table { width:100%; border-collapse:collapse; margin:10px 0 14px; font-size:13px; }
th, td { border:1px solid #e4e7ed; padding:8px 11px; text-align:left; vertical-align:top; line-height:1.7; }
th { background:#f4f8fd; color:#143b68; font-weight:700; }
.issue { border:1px solid #e4e7ed; border-radius:14px; padding:15px 18px; margin:10px 0; background:#fff; box-shadow:0 6px 18px rgba(15,35,60,.04); }
.issue-header { display:flex; justify-content:space-between; align-items:center; margin-bottom:9px; }
.issue-title { font-weight:700; font-size:14px; }
.badge { display:inline-block; padding:2px 9px; border-radius:10px; font-size:11px; color:#fff; margin-left:6px; }
.badge-critical{background:var(--critical)} .badge-serious{background:var(--serious)} .badge-general{background:var(--general)} .badge-hold{background:#7c3aed}
.issue-field { margin:6px 0; font-size:13px; }
.issue-label { font-weight:700; color:#606266; display:inline-block; min-width:70px; }
.context { background:#fef0f0; padding:4px 8px; border-radius:4px; color:#c45656; font-family:'Courier New',monospace; font-size:12px; word-break:break-all; }
.advice-panel { margin-top:9px; padding:11px 13px; border:1px solid #d7e6f7; border-radius:12px; background:#f8fbff; }
.compare-label { font-weight:700; color:#163f6f; margin-bottom:7px; font-size:13px; }
.comparison-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.before-box,.after-box { padding:10px 12px; border-radius:10px; line-height:1.6; font-size:12px; word-break:break-all; }
.before-box { background:#fffafa; border:1px solid #f4caca; color:#7f1d1d; }
.after-box { background:#f6fdf8; border:1px solid #cdebd6; color:#14532d; }
.box-label { display:block; color:#667085; font-size:11px; font-weight:700; margin-bottom:4px; }
.footer { margin:30px 40px 0; text-align:center; color:#909399; font-size:12px; border-top:1px solid #ebeef5; padding-top:16px; }
.flow-wrap { margin:14px 0 4px; padding:12px 16px; border:1px solid #dfe5ef; border-radius:14px; background:linear-gradient(180deg,#fff,#f8fbff); }
.flow-svg { display:block; width:100%; height:auto; }
@media(max-width:920px){.meta,.comparison-grid{grid-template-columns:1fr}.summary-grid{grid-template-columns:repeat(2,1fr)}.section{padding:0 22px}.hero{padding:24px 22px 38px}.meta{margin:-22px 22px 0}}
"""

LEVEL_CN = {'S': '严重', 'M': '重要', 'L': '一般'}
LEGACY = {'严重': '严重', '重要': '重要', '一般': '一般', '中': '重要', '低': '一般'}


def level_of(lvl):
    """级别列 → 严重/重要/一般。前缀 S/M/L 即级别，中文级别名优先。"""
    s = (lvl or '').strip()
    for k in ('严重', '重要', '一般', '中', '低'):
        if k in s:
            return LEGACY[k]
    m = re.match(r'([SML])', s.upper())
    return LEVEL_CN[m.group(1)] if m else '一般'


def parse_md(path):
    t = open(path, encoding="utf-8").read()
    # 定位问题清单表 + 待人工裁定表（两节都抓）
    m = re.search(r'## 三、问题清单(.*?)(?=\n## 四、|\Z)', t, re.S)
    block = m.group(1) if m else t
    mh = re.search(r'## 四、待人工裁定(.*?)(?=\n## |\n> |\Z)', t, re.S)
    hold_block = mh.group(1) if mh else ''
    issues, holds = [], []
    for ln in block.splitlines():
        if not ln.startswith('|'): continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(cells) < 3: continue
        if cells[0] in ('级别', '事项', '---') or set(cells[0]) <= set('-: '): continue
        # 0 问题报告的占位行 `| — | — | 未发现原文可证实的真实问题 |` 不是真问题，不计卡片
        if cells[0] in ('—', '-', '–'): continue
        issues.append(cells[:3])
    for ln in hold_block.splitlines():
        if not ln.startswith('|'): continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(cells) < 3: continue
        if cells[0] in ('事项', '级别', '---') or set(cells[0]) <= set('-: '): continue
        # 0 待裁定报告的占位行 `| — | — | 无 |` 不是真待裁定，不计卡片
        if cells[0] in ('—', '-', '–'): continue
        holds.append(cells[:3])
        if cells[0] in ('级别', '---') or set(cells[0]) <= set('-: '): continue
        if not re.match(r'^(严重|重要|一般|中|低)\s*[SML]?\d*', cells[0]): continue
        issues.append(cells[:3])
    # 元信息
    def meta(k):
        mm = re.search(r'\|\s*' + k + r'\s*\|\s*([^|]+)\|', t)
        return mm.group(1).strip() if mm else ''
    return issues, holds, meta, t


def parse_section1(t):
    """解析「一、审核维度与问题分布」的 指标|数值 表，返回 [(指标, 数值)]。"""
    m = re.search(r'##\s*一、审核维度与问题分布(.*?)(?=\n## |\n# |\Z)', t, re.S)
    if not m: return []
    rows = []
    for ln in m.group(1).splitlines():
        if not ln.startswith('|'): continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(cells) < 2: continue
        if cells[0] in ('指标', '---') or set(cells[0]) <= set('-: '): continue
        if set(cells[1]) <= set('-: '): continue
        rows.append((cells[0], cells[1]))
    return rows


def parse_dims(rows):
    """从第一节行里挑出维度分项，按条数降序。

    两种 md 写法都要吃（2026-12-17 实测踩到的坑）：
      A 分项式（旧模板）  `| 语言质量 | 18 |`  —— 每维度一行、值是纯数字
      B 单行式（现用）    `| 维度占比 | 语言质量 18（58%）/ 格式排版 7（23%）/ … |`
    只支持 A 时，B 格式解析为空 → HTML 里连「维度占比」这四个字都不出现，
    自检报「缺模板强制项 ['维度占比']」，明明是 md 写对了、脚本没认。
    """
    fixed = ('问题总数', '分级占比', '严重 / 重要 / 一般', '严重/重要/一般', '维度占比', '待人工裁定', '放行结论')
    out = []
    for k, v in rows:
        if k in fixed:
            # B 式：把「维度名 N（P%）」逐组抓出来
            if k == '维度占比':
                for name, num in re.findall(r'([\u4e00-\u9fa5A-Za-z]+)\s*(\d+)\s*(?:[（(]\s*\d+\s*%\s*[）)])?', v):
                    if name not in ('严重', '重要', '一般', '条'):
                        out.append((name, int(num)))
            continue
        if not re.fullmatch(r'\d+', v):
            continue
        out.append((k, int(v)))
    return sorted(out, key=lambda x: -x[1])


def parse_basis(t):
    """抓「审核依据」那一句（模板正文加粗形式或普通形式）。"""
    m = re.search(r'^(?:\*\*审核依据\*\*[^\n：:]*|审核依据)\s*[：:]\s*(.+)$', t, re.M)
    if m: return m.group(1).strip()
    m = re.search(r'\*\*审核依据\*\*[^：:]*[：:]\s*(.+)', t)
    return m.group(1).strip() if m else ''


DEFAULT_GRADES = [
    ('严重', '影响法规符合性、人身安全或核心功能边界', '发布前必须关闭'),
    ('重要', '影响一致性、可追溯性或用户正确理解', '发布前修订或 QA 确认接受'),
    ('一般', '语言、格式、排版，不影响安全与主要功能', '下版批量修订'),
    ('待裁定', '缺产品分类 / 官方原文 / 图片核实依据，无法定级', '挂起，不进问题表'),
]


def parse_grades(t):
    """解析「二、审核口径」内的分级标准表，取第一张 3 列表。失败回退默认。"""
    m = re.search(r'##\s*二、审核口径(.*?)(?=\n## |\n# |\Z)', t, re.S)
    if not m: return []
    rows = []
    for ln in m.group(1).splitlines():
        if not ln.startswith('|'): continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(cells) < 3: continue
        if cells[0] == '级别' or set(cells[0]) <= set('-: '): continue
        rows.append((cells[0], cells[1], cells[2]))
    return rows


def split_issue(text):
    """把 '原文 → 问题 → 建议' 拆成 orig/prob/before/after"""
    parts = [p.strip() for p in text.split('→')]
    orig, prob, sug = '', '', ''
    qs = re.findall(r'`([^`]+)`', parts[0])
    if qs: orig = qs[0]
    elif parts: orig = parts[0]
    if len(parts) >= 2: prob = parts[1]
    if len(parts) >= 3: sug = parts[2]
    elif len(parts) == 2: sug = parts[1]
    # before = 原文里的错误词（短引号），after = 建议里的正确词
    quotes = re.findall(r'`([^`]+)`', text)
    before = quotes[0] if quotes else orig[:60]
    after = sug if sug else '（见建议）'
    return orig, prob or '见问题表', before, after


def split_hold(desc):
    """把待裁定说明列拆成 orig/prob/before/after。

    md 待裁定表只有 3 列（事项|位置|说明），说明列约定写
    `原文 → 问题 → 修改建议/需谁确认`。只写一段时也兼容：整段当说明，前后框留空。
    """
    text = (desc or '').strip()
    parts = [p.strip() for p in text.split('→') if p.strip()]
    if not parts:
        return '', '', '', text
    orig = ''
    qs = re.findall(r'`([^`]+)`', parts[0])
    if qs:
        orig = qs[0]
    elif len(parts[0]) <= 160:
        orig = parts[0]
    prob = parts[1] if len(parts) >= 2 else ''
    sug = parts[2] if len(parts) >= 3 else (parts[1] if len(parts) == 2 else '')
    before = orig or '—'
    after = sug or '—'
    return orig, prob, before, after


def basis_svg(total, cnt, n_holds):
    """审核依据的三段流程图（依据来源 → 判定流程 → 输出），数字随报告自动算。"""
    serious = cnt['严重']; important = cnt['重要']; general = cnt['一般']
    return f'''<div class="flow-wrap">
<svg class="flow-svg" viewBox="0 0 980 340" role="img" aria-label="审核依据与判定流程示意">
  <defs><marker id="basisArw" markerWidth="9" markerHeight="9" refX="7" refY="3" orient="auto"><path d="M0,0 L7,3 L0,6 Z" fill="#2f76c9"/></marker></defs>
  <text x="20" y="18" font-size="13" font-weight="700" fill="#143b68">① 依据来源</text>
  <g font-family="Microsoft YaHei,Arial,sans-serif">
    <rect x="20" y="28" width="220" height="54" rx="10" fill="#f4f8fd" stroke="#cfe0f5"/>
    <text x="130" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#143b68">审核规范（七维度）</text>
    <text x="130" y="69" text-anchor="middle" font-size="11" fill="#667085">分级 + 维度定义</text>
    <rect x="260" y="28" width="220" height="54" rx="10" fill="#f4f8fd" stroke="#cfe0f5"/>
    <text x="370" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#143b68">错误清单 / 风格指南</text>
    <text x="370" y="69" text-anchor="middle" font-size="11" fill="#667085">具体错例与写作口径</text>
    <rect x="500" y="28" width="220" height="54" rx="10" fill="#f4f8fd" stroke="#cfe0f5"/>
    <text x="610" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#143b68">判定内核 skill</text>
    <text x="610" y="69" text-anchor="middle" font-size="11" fill="#667085">发散核验 · 误报边界</text>
    <rect x="740" y="28" width="220" height="54" rx="10" fill="#f4f8fd" stroke="#cfe0f5"/>
    <text x="850" y="50" text-anchor="middle" font-size="13" font-weight="700" fill="#143b68">源手册人工批注</text>
    <text x="850" y="69" text-anchor="middle" font-size="11" fill="#667085">已裁定输入</text>
  </g>
  <g stroke="#2f76c9" stroke-width="1.5" marker-end="url(#basisArw)">
    <line x1="130" y1="83" x2="130" y2="100"/><line x1="370" y1="83" x2="370" y2="100"/>
    <line x1="610" y1="83" x2="610" y2="100"/><line x1="850" y1="83" x2="850" y2="100"/>
  </g>
  <line x1="130" y1="106" x2="850" y2="106" stroke="#cfe0f5" stroke-width="1.5"/>
  <line x1="490" y1="106" x2="490" y2="126" stroke="#2f76c9" stroke-width="1.6" marker-end="url(#basisArw)"/>
  <text x="20" y="150" font-size="13" font-weight="700" fill="#143b68">② 判定流程（六道门禁 · 问题表与待裁定节同过）</text>
  <g font-family="Microsoft YaHei,Arial,sans-serif" font-size="12" fill="#1e4e8c">
    <path d="M20,160 h142 l14,14 -14,14 h-142 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <path d="M178,160 h142 l14,14 -14,14 h-142 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <path d="M336,160 h142 l14,14 -14,14 h-142 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <path d="M494,160 h142 l14,14 -14,14 h-142 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <path d="M652,160 h142 l14,14 -14,14 h-142 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <path d="M810,160 h150 l14,14 -14,14 h-150 l14,-14 Z" fill="#e8f1fb" stroke="#bcd6f2"/>
    <text x="91" y="186" text-anchor="middle" font-weight="700">逐字命中</text>
    <text x="249" y="186" text-anchor="middle" font-weight="700">免报过滤</text>
    <text x="407" y="186" text-anchor="middle" font-weight="700">跨型号比对</text>
    <text x="565" y="186" text-anchor="middle" font-weight="700">片段推断</text>
    <text x="723" y="186" text-anchor="middle" font-weight="700">章节名定位</text>
    <text x="885" y="186" text-anchor="middle" font-weight="700">上下文完整</text>
  </g>
  <line x1="490" y1="202" x2="490" y2="224" stroke="#2f76c9" stroke-width="1.6" marker-end="url(#basisArw)"/>
  <text x="20" y="248" font-size="13" font-weight="700" fill="#143b68">③ 输出</text>
  <rect x="20" y="258" width="450" height="56" rx="10" fill="#fff8ec" stroke="#f3d9a8"/>
  <text x="245" y="280" text-anchor="middle" font-size="13" font-weight="700" fill="#8a5a00">问题清单 {total} 条</text>
  <text x="245" y="299" text-anchor="middle" font-size="11" fill="#a1742c">严重 {serious} / 重要 {important} / 一般 {general}</text>
  <rect x="510" y="258" width="450" height="56" rx="10" fill="#f4f6f9" stroke="#d9dfe8"/>
  <text x="735" y="280" text-anchor="middle" font-size="13" font-weight="700" fill="#4b5563">待人工裁定 {n_holds} 条</text>
  <text x="735" y="299" text-anchor="middle" font-size="11" fill="#7a8494">跨章节一致性 / 需产品·法规团队确认</text>
</svg>
</div>'''


def esc(x): return html.escape(str(x))


def skill_version():
    """读 skill 根的 VERSION，写进 HTML 的 meta 供 version_check.py 回溯。"""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'VERSION')
    try:
        return io.open(p, encoding='utf-8').read().strip()
    except Exception:
        return 'unknown'


def render(issues, holds, meta, title, rows=None, basis='', grades=None):
    rows = rows or []
    grades = grades or []

    # —— 统计自算（不信任 md 声明，md 只作对照） ——
    cnt = {'严重': 0, '重要': 0, '一般': 0}
    for cells in issues:
        cnt[level_of(cells[0])] += 1
    total = len(issues)
    mismatch = ''
    for k, v in rows:
        if k == '问题总数' and v.strip() != str(total):
            mismatch = f'md 声明 {v} 条 ≠ 实际 {total} 行'
    dims = parse_dims(rows)
    conclude = next((v for k, v in rows if k == '放行结论'), '')
    if not conclude:
        conclude = '修订后发布' if cnt['严重'] else ('修订后发布' if cnt['重要'] else '可发布')

    p = [f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="generator-skill-version" content="{esc(skill_version())}"><title>{esc(title)}</title><style>{CSS}</style></head><body><div class="container">
<div class="hero"><h1>技术文档审核报告</h1><p>{esc(title)}</p></div>
<div class="meta">
<div class="meta-card"><div class="meta-label">文件名称</div><div class="meta-value">{esc(meta('文件名称'))}</div></div>
<div class="meta-card"><div class="meta-label">版本 / 编号</div><div class="meta-value">{esc(meta('版本 / 编号'))}</div></div>
<div class="meta-card"><div class="meta-label">审核工具</div><div class="meta-value">{esc(meta('审核工具'))}</div></div>
<div class="meta-card"><div class="meta-label">审核日期</div><div class="meta-value">{esc(meta('审核日期'))}</div></div>
</div><div class="section">
<div class="callout">定位口径：位置为<b>真实章节名（章&gt;节&gt;小节）</b>，不使用页码；原文片段带上下文，可整段复制到文档搜索定位。每条含<b>原文</b>与<b>修改前后对比</b>。</div>
<h2>一、审核维度与问题分布</h2>
<div class="summary-grid">
<div class="summary-card card-general"><div class="num">{total}</div><div class="label">问题总数</div></div>
<div class="summary-card card-critical"><div class="num">{cnt['严重']}</div><div class="label">严重</div></div>
<div class="summary-card card-serious"><div class="num">{cnt['重要']}</div><div class="label">重要</div></div>
<div class="summary-card card-general"><div class="num">{cnt['一般']}</div><div class="label">一般</div></div>
<div class="summary-card card-dim"><div class="num">{len(holds)}</div><div class="label">待人工裁定</div></div>
</div>
<table><thead><tr><th>指标</th><th>数值</th></tr></thead><tbody>
<tr><td>问题总数</td><td>{total}</td></tr>
<tr><td>分级占比</td><td>严重 {cnt['严重']}（{round(cnt['严重']*100/total) if total else 0}%）/ 重要 {cnt['重要']}（{round(cnt['重要']*100/total) if total else 0}%）/ 一般 {cnt['一般']}（{round(cnt['一般']*100/total) if total else 0}%）</td></tr>"""]

    # 0 问题册 dims 为空也必须出这一行，否则自检报「缺模板强制项 维度占比」
    if dims:
        dim_txt = ' / '.join(f'{k} {v}（{round(v*100/total) if total else 0}%）' for k, v in dims)
    else:
        dim_txt = '无（0%）'
    p.append(f'<tr><td>维度占比</td><td>{esc(dim_txt)}</td></tr>')
    p.append(f"""<tr><td>待人工裁定</td><td>{len(holds)} 条</td></tr>
<tr><td>放行结论</td><td>{esc(conclude)}</td></tr>
</tbody></table>""")

    if basis:
        # v3.1.0：审核依据 = 一句话 + SVG 流程图（原文只写一句，图由脚本生成）
        p.append(f'<p style="font-size:13px;line-height:1.8;color:#2a4365"><b>审核依据</b>：{esc(basis)}下图为判定链路的可视化摘要。</p>')
        p.append(basis_svg(total, cnt, len(holds)))

    # —— 第二节 审核口径：只放分级标准表 ——
    p.append('<h2>二、审核口径</h2><h3>分级标准</h3><table><thead><tr><th>级别</th><th>判什么</th><th>处置</th></tr></thead><tbody>')
    for lv, what, act in (grades or DEFAULT_GRADES):
        p.append(f'<tr><td><b>{esc(lv)}</b></td><td>{esc(what)}</td><td>{esc(act)}</td></tr>')
    p.append('</tbody></table>')

    # —— 第三节 问题清单 ——
    p.append(f'<h2>三、问题清单（{total} 条）</h2>')
    for cells in issues:
        lvl, loc, txt = cells[0], cells[1], cells[2]
        orig, prob, before, after = split_issue(txt)
        lname = level_of(lvl)
        cls = {'严重': 'badge-critical', '重要': 'badge-serious', '一般': 'badge-general'}[lname]
        p.append(f"""<div class="issue"><div class="issue-header"><div class="issue-title">{esc(lvl)}</div><div><span class="badge {cls}">{esc(lname)}</span></div></div>
<div class="issue-field"><span class="issue-label">位置：</span>{esc(loc)}</div>
<div class="issue-field"><span class="issue-label">原文片段：</span><span class="context">{esc(orig)}</span></div>
<div class="issue-field"><span class="issue-label">问题：</span>{esc(prob)}</div>
<div class="advice-panel"><div class="compare-label">修改建议</div><div class="comparison-grid"><div class="before-box"><span class="box-label">修改前</span>{esc(before)}</div><div class="after-box"><span class="box-label">修改后</span>{esc(after)}</div></div></div></div>""")
    if holds:
        # v3.1.0：待裁定同款卡片化，读 3 列（事项|位置|说明），说明列按 → 拆三段
        p.append(f'<h2>四、待人工裁定（{len(holds)} 条）</h2>')
        for i, h in enumerate(holds, 1):
            orig, prob, before, after = split_hold(h[2])
            hid = f'H{i:02d}'
            p.append(f"""<div class="issue"><div class="issue-header"><div class="issue-title">{hid}　{esc(h[0])}</div><div><span class="badge badge-hold">待裁定</span></div></div>
<div class="issue-field"><span class="issue-label">位置：</span>{esc(h[1])}</div>
<div class="issue-field"><span class="issue-label">原文片段：</span><span class="context">{esc(orig)}</span></div>
<div class="issue-field"><span class="issue-label">问题：</span>{esc(prob or h[2])}</div>
<div class="advice-panel"><div class="compare-label">需确认 / 修改建议</div><div class="comparison-grid"><div class="before-box"><span class="box-label">修改前</span>{esc(before)}</div><div class="after-box"><span class="box-label">修改后</span>{esc(after)}</div></div></div></div>""")
    p.append(f'</div><div class="footer">审核工具：WorkBuddy（AI 文档审核）<br>生成 skill 版本：{esc(skill_version())}</div></div></body></html>')
    return "\n".join(p), mismatch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", help="审核报告 md")
    ap.add_argument("--fragments", help="Dify 模式C 卡片片段文件（可选，预留）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="审核报告（可视化）")
    args = ap.parse_args()
    if args.fragments:
        print("模式C片段直出暂未实现，请先用 --md 从报告解析")
        return
    if not args.md:
        ap.error("需 --md <报告.md>")
    issues, holds, meta, t = parse_md(args.md)
    rows = parse_section1(t)
    basis = parse_basis(t)
    grades = parse_grades(t)
    out, mismatch = render(issues, holds, meta, args.title, rows=rows, basis=basis, grades=grades)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    open(args.out, "w", encoding="utf-8").write(out)
    # 校验
    left = re.findall(r'p\d{1,3}(?![\w])', out)
    print(f"生成: {args.out} ({len(out)} chars)")
    print(f"问题卡片 {len(issues)} / 待裁定 {len(holds)} / 页码残留 {len(left)}")
    # 结构自检：模板强制项必须出现在 HTML 里
    checks = {
        '一、审核维度与问题分布': '一、审核维度与问题分布' in out,
        '问题总数': '问题总数' in out,
        '分级占比': '分级占比' in out,
        '维度占比': '维度占比' in out or bool(parse_dims(rows)),
        '待人工裁定': '待人工裁定' in out,
        '放行结论': '放行结论' in out,
        '审核依据': '审核依据' in out,
        '审核依据流程图': 'basisArw' in out,
        '二、审核口径': '二、审核口径' in out,
        '分级标准': '分级标准' in out,
    }
    missing = [k for k, v in checks.items() if not v]
    if missing:
        print(f"WARN: HTML 缺模板强制项 {missing}")
    else:
        print(f"结构自检: 模板 {len(checks)} 项齐全")
    if mismatch:
        print(f"WARN: 统计不一致 — {mismatch}")
    if left:
        print("WARN: 仍有页码残留，请检查位置列是否用了真实章节名")


if __name__ == "__main__":
    main()
