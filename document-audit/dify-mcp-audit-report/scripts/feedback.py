# -*- coding: utf-8 -*-
"""反馈闭环的可执行入口：记一条 / 看待办 / 标已处理。

用法:
  # 1. 同事反馈误报，当场记（不用手写 markdown）
  python scripts/feedback.py add \
      --scene "同事跑 T7+ R02 待裁定" \
      --phenom "Litecall 被判拼写错误" \
      --ruling "产品术语，随定版软件更新，不报" \
      --route "false_positive_baseline.md"

  # 2. 看哪些待回灌（同类 2 次会标 [回灌]）
  python scripts/feedback.py pending

  # 3. 回灌完标已处理（N 是 pending 里的序号）
  python scripts/feedback.py done 1 --version v3.2.4

  # 4. 合并同事发来的误报案例库到主库（作者收作业用；去重、标来源人）
  python scripts/feedback.py --workspace <工作区> merge \
      --src <同事的误报案例库.md> --who <来源人> [--dry-run]

  # 5. 导出误报案例库（交给作者导入 Dify 知识库，同事不碰后台）
  python scripts/feedback.py export --out <工作区>/误报案例库.md

数据文件: <workspace>/误报案例库.md（追加，不覆盖）。
**刻意放在 skill 目录外**——同事本地 skill 是分发包生成物，重发包会覆盖 skill 内的 LOG.md；
案例库在工作区独立文件，发包碰不到，对话写完直接收这个文件即可，不用每次 export。
"""
import os, io, re, sys, argparse, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASE_NAME = '误报案例库.md'
LOG = os.path.join(os.getcwd(), CASE_NAME)  # main() 按 --workspace 重设


def read():
    return io.open(LOG, encoding='utf-8').read() if os.path.exists(LOG) else ''


def entries(text):
    """解析成 [{date, title, lines, status, index}]"""
    out = []
    cur = None
    for ln in text.splitlines():
        if ln.startswith('## '):
            if cur:
                out.append(cur)
            cur = {'title': ln[3:].strip(), 'lines': [], 'date': ''}
            m = re.match(r'(\d{4}-\d{2}-\d{2})', cur['title'])
            cur['date'] = m.group(1) if m else ''
        elif cur is not None:
            cur['lines'].append(ln)
    if cur:
        out.append(cur)
    for i, e in enumerate(out):
        st = ''
        for ln in e['lines']:
            if ln.startswith('- [状态]'):
                st = ln.split(']', 1)[1].strip()
                break
        e['status'] = st
        e['index'] = i
    return out


def cmd_add(args):
    today = datetime.date.today().isoformat()
    # 来源类型：人工误报（用户/同事发截图裁定，进误报库统计）vs 自测发现（脚本bug/验证项，不进统计）
    src = args.source or 'human'
    src_label = ('人工误报' if src == 'human' else '自测发现（非人工误报，不计入误报库命中统计）')
    parts = ['## ' + today + '（' + args.scene + '）',
             '- [来源类型] ' + src_label,
             '- [场景] ' + args.scene,
             '- [现象] ' + args.phenom,
             '- [裁定] ' + args.ruling,
             '- [回灌] ' + (args.route or '待定'),
             '- [状态] 待处理',
             '']
    with io.open(LOG, 'a', encoding='utf-8') as f:
        f.write('\n'.join(parts) + '\n')
    print('已记录:', args.scene)

    # 同类计数：只统计人工误报（自测发现不触发"同类2次回灌"）
    text = read()
    key = args.ruling[:12]
    hits = sum(1 for e in entries(text)
               if key in '\n'.join(e['lines'])
               and '自测发现' not in '\n'.join(e['lines']))
    if hits >= 2:
        print('⚠ 同类反馈已累计 %d 次 → 按规则应回灌' % hits)
    else:
        print('同类计数 %d（满 2 次触发回灌）' % hits)


def cmd_pending(args):
    es = entries(read())
    pend = [e for e in es if e['status'].startswith('待处理')]
    if not pend:
        print('无待处理反馈')
        return
    for e in pend:
        phen = next((l for l in e['lines'] if l.startswith('- [现象]')), '')
        rout = next((l for l in e['lines'] if l.startswith('- [回灌]')), '')
        print('[%d] %s' % (e['index'], e['title']))
        print('    ' + phen[:120])
        print('    ' + rout[:120])
    print('共 %d 条。回灌后用: feedback.py done <序号> --version vX.Y' % len(pend))


def cmd_done(args):
    text = read()
    es = entries(text)
    if args.index < 0 or args.index >= len(es):
        sys.exit('序号越界，先跑 pending 看序号')
    e = es[args.index]
    old = '- [状态] ' + e['status']
    new = '- [状态] 已处理（版本 %s, %s）' % (args.version, datetime.date.today().isoformat())
    # 只替换该条目范围内的状态行
    head = '## ' + e['title']
    start = text.find(head)
    if start < 0:
        sys.exit('定位失败')
    end = text.find('\n## ', start + 1)
    if end < 0:
        end = len(text)
    block = text[start:end]
    if old not in block:
        sys.exit('状态行未找到')
    block = block.replace(old, new, 1)
    text = text[:start] + block + text[end:]
    io.open(LOG, 'w', encoding='utf-8').write(text)
    print('已标处理:', e['title'], '->', args.version)


def cmd_export(args):
    """把误报裁定导出成可导入 Dify 知识库的案例库文档。

    注意：规则类知识库召回实测仅 0~4 次，**导出的是案例库（辅助召回），不是免报门禁**；
    免报门禁仍以 skill 的 false_positive_baseline.md 与服务端 SYSTEM 提示词为准。
    同事导出后交给作者，由作者在 Dify 后台导入（同事无后台权限）。
    """
    es = entries(read())
    # 只导出有裁定、且裁定为"误报/不报/专用写法"类的条目
    picked = []
    for e in es:
        # 自测发现（脚本bug/验证项）不是人工误报，不导出进知识库案例卡
        if any('自测发现' in l for l in e['lines'] if l.startswith('- [来源类型]')):
            continue
        ruling = next((l.split(']', 1)[1].strip() for l in e['lines'] if l.startswith('- [裁定]')), '')
        phen = next((l.split(']', 1)[1].strip() for l in e['lines'] if l.startswith('- [现象]')), '')
        scene = next((l.split(']', 1)[1].strip() for l in e['lines'] if l.startswith('- [场景]')), '')
        if not ruling:
            continue
        # 只导出"误报裁定"类：裁定文本必须以裁定词开头。
        # 不能用 `k in ruling` 子串匹配——流程条目正文里提一句"误报差异在 skill 执行层"
        # 也会被误收（v3.2.6 实测案例1 脏数据）。
        # 前缀只认纯误报裁定词；"保留/正常/专用"太宽，会收进
        # "保留本 skill 为主流程"这类流程决策（v3.2.6 实测）。
        if not ruling.startswith(('误报', '可不报', '不报')):
            continue
        picked.append((e['date'], scene, phen, ruling))

    if not picked:
        print('无可导出的误报裁定')
        return

    out = ['# 误报案例库（同事反馈 · 可导入 Dify 知识库）', '',
           '> 类型：案例库（辅助召回）｜**不是免报门禁**。免报门禁以 skill 的 false_positive_baseline.md 与服务端 SYSTEM 提示词为准。',
           '> 由 feedback.py export 生成，作者在 Dify 后台导入。规则类文档召回实测 0~4 次，本库只作召回辅助。', '',
           '> 每条案例独立成块（≤901 字符），便于 Dify 切分。', '']
    for i, (date, scene, phen, ruling) in enumerate(picked, 1):
        out += ['## 案例 %d｜%s' % (i, scene), '',
                '- 场景：' + scene,
                '- 现象：' + phen,
                '- 正确裁定：' + ruling,
                '- 裁定日期：' + date, '']

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    io.open(args.out, 'w', encoding='utf-8').write('\n'.join(out))
    print('已导出 %d 条误报案例 -> %s' % (len(picked), args.out))
    print('交给作者在 Dify 后台导入；不要直接改服务端。')


def _field_from_lines(lines, name):
    """从条目行里取字段，兼容反馈日志 `- [现象]` 与案例卡 `- 现象：` 两种写法。"""
    for l in lines:
        for tag in ('- [%s]' % name, '- %s：' % name, '- %s:' % name):
            if l.startswith(tag):
                return l[len(tag):].strip()
    return ''


def _fp_key(scene, phenom, ruling):
    """跨文件去重指纹：去空白与常见标点，场景+现象+裁定三段拼接。"""
    s = '|'.join([scene or '', phenom or '', ruling or ''])
    s = re.sub(r'\s+', '', s)
    s = re.sub(r'[，。、；：？！,.;:?!（）()\[\]【】「」『』“”"\'·—\-_|/\\]', '', s)
    return s.lower()


def parse_source(text):
    """解析来源 md：兼容 feedback add 的反馈日志 与 export 的案例卡两种格式。"""
    blocks, cur = [], None
    for ln in text.splitlines():
        if ln.startswith('## '):
            if cur:
                blocks.append(cur)
            title = ln[3:].strip()
            m = re.match(r'(\d{4}-\d{2}-\d{2})', title)
            scene = ''
            if m:
                rest = title[m.end():].strip()
                if rest.startswith('（') and rest.endswith('）'):
                    scene = rest[1:-1]
                elif rest:
                    scene = rest
            elif '｜' in title:
                scene = title.split('｜', 1)[1].strip()
            elif '|' in title:
                scene = title.split('|', 1)[1].strip()
            cur = {'date': m.group(1) if m else '', 'scene': scene, 'lines': []}
        elif cur is not None:
            cur['lines'].append(ln)
    if cur:
        blocks.append(cur)
    out = []
    for c in blocks:
        phen = _field_from_lines(c['lines'], '现象')
        rul = _field_from_lines(c['lines'], '裁定') or _field_from_lines(c['lines'], '正确裁定')
        if not (phen or rul):
            continue
        out.append({'date': c['date'] or _field_from_lines(c['lines'], '裁定日期'),
                    'scene': _field_from_lines(c['lines'], '场景') or c['scene'],
                    'phenom': phen, 'ruling': rul,
                    'route': _field_from_lines(c['lines'], '回灌')})
    return out


def cmd_merge(args):
    """把同事发来的误报案例库合并进主库：去重、标来源人、保留状态待处理。"""
    src = os.path.abspath(args.src)
    if src == os.path.abspath(LOG):
        sys.exit('来源文件就是主库本身，无需合并')
    if not os.path.exists(src):
        sys.exit('来源文件不存在: ' + src)
    who = args.who or os.path.splitext(os.path.basename(src))[0]
    main_text = read()
    src_items = parse_source(io.open(src, encoding='utf-8').read())
    if not src_items:
        sys.exit('来源文件未解析到可合并条目: ' + src)

    keys, rulings = set(), set()
    for e in entries(main_text):
        sc = _field_from_lines(e['lines'], '场景') or e['title']
        ph = _field_from_lines(e['lines'], '现象')
        ru = _field_from_lines(e['lines'], '裁定')
        keys.add(_fp_key(sc, ph, ru))
        if ru:
            rulings.add(ru)

    add, dup, near = [], 0, []
    for it in src_items:
        k = _fp_key(it['scene'], it['phenom'], it['ruling'])
        if k in keys:
            dup += 1
            continue
        if it['ruling'] and it['ruling'] in rulings:
            near.append(it)  # 裁定相同但场景/现象不同 → 保留，提示人工确认
        keys.add(k)
        if it['ruling']:
            rulings.add(it['ruling'])
        add.append(it)

    print('来源: %s（来源人: %s）' % (src, who))
    print('解析 %d 条；重复跳过 %d 条；新增 %d 条' % (len(src_items), dup, len(add)))
    for it in near:
        print('  [疑似同类·已保留] %s' % (it['scene'] or it['phenom'])[:70])
    if args.dry_run:
        print('[dry-run] 未写入')
        return
    if not add:
        print('无新增，主库未改动')
        return

    today = datetime.date.today().isoformat()
    parts = []
    for it in add:
        scene = it['scene'] or '同事反馈合并'
        parts += ['## %s（%s）' % (it['date'] or today, scene),
                  '- [场景] ' + scene,
                  '- [现象] ' + it['phenom'],
                  '- [裁定] ' + it['ruling'],
                  '- [回灌] ' + (it['route'] or '待定'),
                  '- [来源] ' + who,
                  '- [状态] 待处理',
                  '']
    prefix = '\n' if main_text and not main_text.endswith('\n\n') else ''
    with io.open(LOG, 'a', encoding='utf-8') as f:
        f.write(prefix + '\n'.join(parts) + '\n')
    print('已追加 %d 条 -> %s' % (len(add), LOG))


def main():
    global LOG
    ap = argparse.ArgumentParser()
    ap.add_argument('--workspace', default=os.getcwd(),
                    help='工作区目录，案例库存放在 <workspace>/误报案例库.md（默认当前目录）')
    sub = ap.add_subparsers(dest='cmd')
    a = sub.add_parser('add')
    a.add_argument('--scene', required=True)
    a.add_argument('--phenom', required=True)
    a.add_argument('--ruling', required=True)
    a.add_argument('--route', default='待定')
    a.add_argument('--source', choices=['human', 'self-test'], default='human',
                   help='来源类型：human=用户/同事发截图裁定的人工误报；self-test=自测发现的脚本bug/验证项（默认 human）')
    a.set_defaults(fn=cmd_add)
    p = sub.add_parser('pending')
    p.set_defaults(fn=cmd_pending)
    d = sub.add_parser('done')
    d.add_argument('index', type=int)
    d.add_argument('--version', required=True)
    d.set_defaults(fn=cmd_done)
    x = sub.add_parser('export')
    x.add_argument('--out', required=True, help='导出的知识库案例库 md 路径')
    x.set_defaults(fn=cmd_export)
    mg = sub.add_parser('merge')
    mg.add_argument('--src', required=True, help='同事发来的误报案例库 md 路径')
    mg.add_argument('--who', default='', help='来源人标识，默认取来源文件名')
    mg.add_argument('--dry-run', action='store_true', help='只看合并计划，不写入')
    mg.set_defaults(fn=cmd_merge)
    args = ap.parse_args()
    if not hasattr(args, 'fn'):
        ap.print_help()
        return
    LOG = os.path.join(os.path.abspath(args.workspace), CASE_NAME)
    args.fn(args)


if __name__ == '__main__':
    main()
