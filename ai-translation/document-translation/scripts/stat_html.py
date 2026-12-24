# -*- coding: utf-8 -*-
"""翻译统计报告的 HTML 渲染组件（自包含，无外部依赖）。

供 trans_statics.py 与 stat_aggregate.py 共用：正规 HTML 表格、看板卡片、
CSS 条形图与内联 SVG 饼图，直接在浏览器打开即可查看。
"""
from __future__ import annotations

import html
import math

CATEGORIES = ("tm", "intra", "cross", "ai")
LABELS = {
    "tm": "TM 匹配",
    "intra": "文档内重复",
    "cross": "跨文档重复",
    "ai": "AI 翻译（净）",
}
COLORS = {
    "tm": "#2563eb",
    "intra": "#f59e0b",
    "cross": "#8b5cf6",
    "ai": "#10b981",
}

CSS = """
:root{--bg:#f1f5f9;--card:#ffffff;--ink:#0f172a;--muted:#64748b;--line:#e2e8f0;--accent:#2563eb}
*{box-sizing:border-box}
body{margin:0;padding:28px 20px 48px;background:var(--bg);color:var(--ink);
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
  font-size:14px;line-height:1.6}
.wrap{max-width:1180px;margin:0 auto}
h1{font-size:24px;margin:0 0 6px;font-weight:700;letter-spacing:-.2px}
h2{font-size:17px;margin:0 0 14px;font-weight:700;padding-left:10px;border-left:4px solid var(--accent)}
h3{font-size:14px;margin:18px 0 8px;color:var(--ink)}
.meta{color:var(--muted);font-size:12.5px;margin:2px 0}
.note{background:#eff6ff;border:1px solid #dbeafe;border-radius:8px;padding:10px 14px;
  color:#1e40af;font-size:12.5px;margin:14px 0 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;
  padding:20px 22px;margin:0 0 20px;box-shadow:0 1px 3px rgba(15,23,42,.05)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(165px,1fr));gap:12px;margin-bottom:20px}
.kpi{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--line);
  border-radius:10px;padding:14px 16px;box-shadow:0 1px 3px rgba(15,23,42,.04)}
.kpi .label{font-size:12px;color:var(--muted);font-weight:600}
.kpi .num{font-size:26px;font-weight:700;line-height:1.25;margin:4px 0 2px}
.kpi .pct{font-size:12.5px;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0 4px}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
th{background:#f8fafc;color:#475569;font-weight:700;font-size:12px}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:none}
tbody tr:hover{background:#f8fafc}
.tag{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:7px;vertical-align:middle}
.charts{display:grid;grid-template-columns:1.25fr .75fr;gap:24px;align-items:center;margin-top:18px}
@media(max-width:760px){.charts{grid-template-columns:1fr}}
.bar-row{display:grid;grid-template-columns:112px 1fr 128px;gap:10px;align-items:center;margin:9px 0}
.bar-label{font-size:12.5px;font-weight:600;color:#334155}
.bar-track{height:18px;background:#e2e8f0;border-radius:9px;overflow:hidden}
.bar-fill{height:100%;border-radius:9px;transition:width .3s}
.bar-val{font-size:12px;color:var(--muted);text-align:right;font-variant-numeric:tabular-nums}
.legend{font-size:12.5px;color:#334155;margin-top:10px}
.legend div{margin:4px 0}
.foot{color:var(--muted);font-size:12px;margin:18px 0 0;padding-top:12px;border-top:1px solid var(--line)}
.scroll{overflow-x:auto}
"""


def fmt(n: int) -> str:
    return f"{int(n or 0):,}"


def esc(s) -> str:
    return html.escape(str(s or ""))


def kpi_cards(s: dict) -> str:
    parts = [
        '<div class="kpi" style="border-top-color:#0f172a">'
        '<div class="label">总字数</div>'
        f'<div class="num">{fmt(s["total"])}</div>'
        '<div class="pct">源文本字数合计</div></div>'
    ]
    for c in CATEGORIES:
        parts.append(
            f'<div class="kpi" style="border-top-color:{COLORS[c]}">'
            f'<div class="label">{LABELS[c]}</div>'
            f'<div class="num">{fmt(s[c])}</div>'
            f'<div class="pct">{s[c + "_pct"]:.1f}%　·　{fmt(s[c])} 字</div></div>'
        )
    return '<div class="kpis">' + "".join(parts) + "</div>"


def bars_html(s: dict) -> str:
    rows = []
    for c in CATEGORIES:
        pct = s[c + "_pct"]
        rows.append(
            '<div class="bar-row">'
            f'<div class="bar-label"><span class="tag" style="background:{COLORS[c]}"></span>{LABELS[c]}</div>'
            '<div class="bar-track">'
            f'<div class="bar-fill" style="width:{pct:.2f}%;background:{COLORS[c]}"></div></div>'
            f'<div class="bar-val">{pct:.1f}%　({fmt(s[c])} 字)</div>'
            "</div>"
        )
    legend = "".join(
        f'<div><span class="tag" style="background:{COLORS[c]}"></span>{LABELS[c]}：{fmt(s[c])} 字（{s[c + "_pct"]:.1f}%）</div>'
        for c in CATEGORIES
    )
    return "".join(rows) + f'<div class="legend">{legend}</div>'


def pie_svg(s: dict, size: int = 230) -> str:
    """生成内联 SVG 饼图（不依赖外部库）。"""
    cx = cy = size / 2
    r = size / 2 - 14
    total = sum(s[c] for c in CATEGORIES)
    parts = [
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" '
        'role="img" aria-label="字数构成饼图" xmlns="http://www.w3.org/2000/svg">'
    ]
    if total <= 0:
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#e2e8f0"/>')
    else:
        angle = -math.pi / 2
        for c in CATEGORIES:
            val = s[c]
            if val <= 0:
                continue
            sweep = 2 * math.pi * val / total
            if sweep >= 2 * math.pi - 1e-9:
                parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{COLORS[c]}"/>')
            else:
                x1, y1 = cx + r * math.cos(angle), cy + r * math.sin(angle)
                end = angle + sweep
                x2, y2 = cx + r * math.cos(end), cy + r * math.sin(end)
                large = 1 if sweep > math.pi else 0
                parts.append(
                    f'<path d="M {cx:.2f} {cy:.2f} L {x1:.2f} {y1:.2f} '
                    f'A {r:.2f} {r:.2f} 0 {large} 1 {x2:.2f} {y2:.2f} Z" '
                    f'fill="{COLORS[c]}" stroke="#ffffff" stroke-width="1.5"/>'
                )
                angle = end
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r * 0.48:.2f}" fill="#ffffff"/>')
    parts.append(
        f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-size="12" fill="#64748b">总字数</text>'
        f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" font-size="17" font-weight="700" fill="#0f172a">{fmt(s["total"])}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def charts_block(s: dict) -> str:
    return (
        '<div class="charts">'
        f'<div>{bars_html(s)}</div>'
        f'<div style="text-align:center">{pie_svg(s)}</div>'
        "</div>"
    )


def overview_table(s: dict, has_total: bool = True) -> str:
    head = '<th>总字数</th>' if has_total else ''
    tds = f'<td class="num">{fmt(s["total"])} 字</td>' if has_total else ''
    for c in CATEGORIES:
        head += f'<th><span class="tag" style="background:{COLORS[c]}"></span>{LABELS[c]}（字）</th>'
        tds += f'<td class="num">{fmt(s[c])}</td>'
    for c in CATEGORIES:
        head += f'<th class="num">{LABELS[c]}占比</th>'
        tds += f'<td class="num">{s[c + "_pct"]:.1f}%</td>'
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody><tr>{tds}</tr></tbody></table></div>'


def render_page(title: str, meta_lines: list[str], note: str, body: str, footer: str) -> str:
    meta = "".join(f'<div class="meta">{esc(m)}</div>' for m in meta_lines)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<h1>{esc(title)}</h1>
{meta}
<div class="note">{note}</div>
{body}
<p class="foot">{footer}</p>
</div>
</body>
</html>
"""
