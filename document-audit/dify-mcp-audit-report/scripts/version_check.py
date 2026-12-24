# -*- coding: utf-8 -*-
"""版本自检：确认本地 skill 是最新版，且报告是用哪个版本渲染的。

用法:
  python scripts/version_check.py --workspace <审核工作区>
  python scripts/version_check.py --workspace <审核工作区> --report <报告.html|报告.md>

检查三件事:
  1. 本地 VERSION 与 SKILL.md 顶部版本号是否一致
  2. MANIFEST.json 逐文件 md5 是否与本地 skill 实际文件一致（防手工改过某文件却没升版本）
  3. 工作区里最新的分发包版本号（按版本号解析，不取 mtime）是否 == 本地版本；
     若给 --report，再读 HTML 的 <meta name="generator-skill-version"> 或 md 的版本行，
     判断这份报告是哪个版本生成的。

退出码: 0=全过；1=有不一致（不要拿这份报告当最新结果）
"""
import os, io, re, sys, json, glob, hashlib, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(65536), b''):
            h.update(c)
    return h.hexdigest()


def vkey(v):
    """v3.2.1 -> (3,2,1)；版本号禁用 mtime 判断"""
    nums = re.findall(r'\d+', v or '')
    return tuple(int(x) for x in nums) if nums else (0,)


def skill_version():
    p = os.path.join(ROOT, 'VERSION')
    a = io.open(p, encoding='utf-8').read().strip() if os.path.exists(p) else ''
    t = io.open(os.path.join(ROOT, 'SKILL.md'), encoding='utf-8').read()
    m = re.search(r'^>\s*版本\s+(v?[\d.]+)', t, re.M)
    b = 'v' + m.group(1).lstrip('v') if m else ''
    return a, b


def manifest_check():
    p = os.path.join(ROOT, 'MANIFEST.json')
    if not os.path.exists(p):
        return None, 'MANIFEST.json 缺失'
    man = json.load(io.open(p, encoding='utf-8'))
    files = man.get('files', {})
    bad = []
    for rel, want in files.items():
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp) or md5(fp) != want:
            bad.append(rel)
    extra = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in ('__pycache__', '.git')]
        for f in fn:
            if f in ('VERSION', 'MANIFEST.json', 'config.md'):
                continue  # VERSION/MANIFEST 是发布产物，不参与自校验（否则自引用永远不一致）
            rel = os.path.relpath(os.path.join(dp, f), ROOT).replace('\\', '/')
            if rel not in files:
                extra.append(rel)
    return (bad, extra), None


def latest_dist(ws):
    hits = glob.glob(os.path.join(ws, 'dify-mcp-audit-report_v*_分发版.zip'))
    hits = [h for h in hits if '.deprecated' not in h]
    if not hits:
        return None, None
    best = max(hits, key=lambda h: vkey(os.path.basename(h)))
    m = re.search(r'v([\d.]+)', os.path.basename(best))
    return 'v' + m.group(1), best


def report_version(path):
    if not path or not os.path.exists(path):
        return None
    t = io.open(path, encoding='utf-8', errors='replace').read()
    m = re.search(r'<meta\s+name="generator-skill-version"\s+content="([^"]+)"', t)
    if m:
        return m.group(1)
    m = re.search(r'生成\s*skill\s*版本[：:]\s*(v[\d.]+)', t)
    return m.group(1) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--report', default=None)
    args = ap.parse_args()

    ok = True
    a, b = skill_version()
    print(f'本地 VERSION   : {a or "(缺失)"}')
    print(f'SKILL.md 顶部  : {b or "(缺失)"}')
    if not a or not b or a != b:
        print('❌ VERSION 与 SKILL.md 版本号不一致/缺失')
        ok = False
    else:
        print('✅ 版本号一致')

    res, err = manifest_check()
    if err:
        print(f'❌ {err}')
        ok = False
    else:
        bad, extra = res
        if bad or extra:
            print(f'❌ 本地 skill 文件与 MANIFEST 不符：改动 {bad} / 新增 {extra}')
            ok = False
        else:
            print(f'✅ 逐文件 md5 与 MANIFEST 一致（{len(json.load(io.open(os.path.join(ROOT,"MANIFEST.json"),encoding="utf-8"))["files"])} 文件）')

    dv, dp = latest_dist(args.workspace)
    if dv:
        print(f'工作区最新分发包: {dv}  ({os.path.basename(dp)})')
        if dv != a:
            print(f'❌ 本地 skill ({a}) ≠ 最新分发包 ({dv})，你用的不是最新版')
            ok = False
        else:
            print('✅ 本地 skill 与最新分发包同版')
    else:
        print('⚠ 工作区未找到有效分发包，跳过包版本对比')

    rv = report_version(args.report)
    if args.report:
        print(f'报告生成版本   : {rv or "(报告没有版本戳，无法回溯)"}')
        if not rv:
            print('❌ 报告无版本戳——无法确认是哪个 skill 版本生成的（v3.2.2+ 渲染才带戳）')
            ok = False
        elif rv != a:
            print(f'⚠ 报告由 {rv} 生成，当前本地是 {a}；若报告在此前产出属正常，否则需重跑')
        else:
            print('✅ 报告与当前 skill 同版')

    print('\n结论:', 'OK，可用最新版跑审核' if ok else 'FAIL，先处理上面 ❌ 再出报告')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
