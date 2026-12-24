# -*- coding: utf-8 -*-
"""版本自检：确认本地 skill 是最新版、文件未被手工改动。

用法:
  python scripts/version_check.py

检查两件事:
  1. VERSION 与 SKILL.md 顶部版本号是否一致
  2. MANIFEST.json 逐文件 md5 是否与本地实际文件一致（防手工改过某文件却没升版本）

退出码: 0=全过；1=有不一致（不要拿这份 skill 当最新版用）
"""
import os
import io
import re
import sys
import json
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


TEXT_EXT = ('.md', '.py', '.json', '.txt')


def md5(p):
    """按 LF 归一化算 md5，避免 Windows git 的 CRLF 检出导致误报。"""
    raw = open(p, 'rb').read()
    if p.lower().endswith(TEXT_EXT):
        raw = raw.replace(b'\r\n', b'\n')
    return hashlib.md5(raw).hexdigest()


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
            if f in ('VERSION', 'MANIFEST.json'):
                continue
            rel = os.path.relpath(os.path.join(dp, f), ROOT).replace('\\', '/')
            if rel not in files:
                extra.append(rel)
    return (bad, extra), 'OK' if not bad and not extra else '文件校验失败'


def main():
    a, b = skill_version()
    errs = []
    if not a or a != b:
        errs.append('VERSION(%s) 与 SKILL.md 顶部版本(%s) 不一致' % (a, b))
    res, msg = manifest_check()
    if res is None:
        errs.append(msg)
    else:
        bad, extra = res
        if bad:
            errs.append('md5 不匹配或缺失: ' + ', '.join(bad))
        if extra:
            errs.append('MANIFEST 未登记的文件: ' + ', '.join(extra))
    if errs:
        for e in errs:
            print('FAIL:', e)
        return 1
    print('OK: %s, 逐文件校验通过' % a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
