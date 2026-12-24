# -*- coding: utf-8 -*-
"""逐页解析诊断 + poor/image_only 页路由（迁移自智能技术文档平台 PDF 链路改造方案 P0-2）。

只做诊断与排序，不产出真阳性（C3 约束）：poor 页的疑点挂 parse:poor、进待人工复核，
不直接放行；不因为诊断信号就判定"缺章节/缺参数"。

用法:
  python pdf_page_diagnostics.py --pdf <送审稿.pdf> --out <诊断.json> [--text <已提取文本.txt>]
输出:
  {"pages":[{page_number,text_chars,garble_ratio,image_block_ratio,block_types,
             noise_repeat_ratio,grade,route,notes}], "summary":{...}}

分级（阈值保守，只标方向，不替人定级）:
  image_only : text_chars < 40 且 image_block_ratio >= 0.30
  poor       : text_chars < 120 或 garble_ratio >= 0.18 或 noise_repeat_ratio >= 0.30
  good       : 其余
route: good -> text ; poor/image_only -> ocr_page（需人工/外部 OCR 补抽，本脚本不跑 OCR）

依赖: PyMuPDF(fitz)。OCR 分页路由只给建议，实际 OCR 需另行执行。
"""
import argparse, io, json, os, re, sys

CJK = re.compile(r'[\u4e00-\u9fff]')
LATIN = re.compile(r'[A-Za-z]')
DIGIT = re.compile(r'\d')
# 异常符号：控制字符、私用区、替换符、孤立 box drawing
GARBLE = re.compile(r'[\ufffd\u0000-\u0008\u000b\u000c\u000e-\u001f\ue000-\uf8ff\u25a0-\u25ff]')


def garble_ratio(text):
    if not text:
        return 0.0
    return round(len(GARBLE.findall(text)) / len(text), 4)


def page_diag(page, pno):
    notes = []
    d = page.get_text('dict', flags=16)  # PRESERVE_WHITESPACE
    text = page.get_text('text') or ''
    blocks = d.get('blocks', [])
    block_types = {'body': 0, 'table': 0, 'header': 0, 'footer': 0, 'caption': 0, 'image': 0}
    img_area = 0.0
    page_area = max(1.0, abs(page.rect.width * page.rect.height))
    for b in blocks:
        if b.get('type') == 1:  # image block
            block_types['image'] += 1
            r = b.get('bbox', (0, 0, 0, 0))
            img_area += max(0.0, (r[2] - r[0]) * (r[3] - r[1]))
            continue
        txt = ''
        for ln in b.get('lines', []):
            for sp in ln.get('spans', []):
                txt += sp.get('text', '')
        t = txt.strip()
        if not t:
            continue
        low = t.lower()
        if low.startswith(('user manual', 'dnbseq', 'mgi')) and len(t) < 60:
            block_types['header'] += 1
        elif re.match(r'^\d{1,3}$', t):
            block_types['footer'] += 1
        elif low.startswith(('table ', 'figure ', '图 ', '表 ')):
            block_types['caption'] += 1
        elif '\t' in t or ' | ' in t:
            block_types['table'] += 1
        else:
            block_types['body'] += 1

    # 页眉页脚重复度：与上一页首尾行相同的比例（本脚本无跨页状态，用本页内重复行近似）
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    uniq = set(lines)
    noise_repeat = round(1 - len(uniq) / len(lines), 4) if lines else 0.0

    text_chars = len(re.sub(r'\s+', '', text))
    gr = garble_ratio(text)
    img_ratio = round(img_area / page_area, 4)
    if text_chars < 40 and img_ratio >= 0.30:
        grade = 'image_only'
    elif text_chars < 120 or gr >= 0.18 or noise_repeat >= 0.30:
        grade = 'poor'
    else:
        grade = 'good'
    route = 'text' if grade == 'good' else 'ocr_page'
    if grade == 'image_only':
        notes.append('图片主导页：文本层可能缺图内文字/图标，须渲染核实，不得据文本层判"缺内容"')
    elif grade == 'poor':
        notes.append('文本层质量差：疑点挂 parse:poor，进待复核，不直接放行')
    if gr >= 0.18:
        notes.append(f'乱码率偏高 {gr:.0%}，疑为 ToUnicode 映射伪影')
    if block_types['image']:
        notes.append(f'含 {block_types["image"]} 个图片块：图标/界面文字可能不在文本层')

    return {
        'page_number': pno,
        'text_chars': text_chars,
        'garble_ratio': gr,
        'image_block_ratio': img_ratio,
        'block_types': block_types,
        'noise_repeat_ratio': noise_repeat,
        'grade': grade,
        'route': route,
        'notes': notes,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    try:
        import fitz
    except ImportError:
        sys.exit('需要 PyMuPDF: pip install pymupdf')

    doc = fitz.open(args.pdf)
    pages = [page_diag(p, i + 1) for i, p in enumerate(doc)]
    doc.close()
    summary = {
        'total_pages': len(pages),
        'good': sum(1 for p in pages if p['grade'] == 'good'),
        'poor': sum(1 for p in pages if p['grade'] == 'poor'),
        'image_only': sum(1 for p in pages if p['grade'] == 'image_only'),
        'ocr_route_pages': [p['page_number'] for p in pages if p['route'] == 'ocr_page'],
        'c3_constraint': '诊断只用于排序/挂诊断/人工提示，不得直接产出高置信真阳性',
    }
    out = {'pages': pages, 'summary': summary}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with io.open(args.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f'逐页诊断: {args.out} | 总 {summary["total_pages"]} 页 | good {summary["good"]} / poor {summary["poor"]} / image_only {summary["image_only"]}')
    if summary['ocr_route_pages']:
        print(f'需 OCR/渲染核实页: {summary["ocr_route_pages"][:30]}{"..." if len(summary["ocr_route_pages"])>30 else ""}')


if __name__ == '__main__':
    main()
