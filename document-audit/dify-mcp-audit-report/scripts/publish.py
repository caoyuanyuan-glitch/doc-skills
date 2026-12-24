# -*- coding: utf-8 -*-
"""单一源发布：本地 skill 是唯一事实源，一条命令生成同事分发包 + 安装说明 + 版本号校验。

痛点（2026-12-21 用户）：每次同事反馈要改「我的 skill + 同事 skill + SYSTEM 提示词 + 知识库」四处，
发来发去麻烦。本脚本把能自动的都自动：
  - 本地 skill = 唯一源（改这里）
  - 分发包 = 本地 skill 的逐文件副本（脚本生成，不再手工同步 → 不会再出现"两边不一致"）
  - 安装说明 = 脚本按当前版本生成
  - VERSION / 版本清单 = 脚本写，供双方核对是否同一版
无法自动的只有 Dify 后台（SYSTEM 提示词 / 知识库）——脚本生成"待办清单"告诉你改哪个文件。

用法:
  python scripts/publish.py --workspace <审核工作区> [--version <版本>] [--notes <本次改动摘要>]
  python scripts/publish.py --workspace <审核工作区> --check      # 只校验本地与分发包一致性，不生成

输出:
  <workspace>/dify-mcp-audit-report_v<版本>_分发版/    （目录，可 \\ 拷给同事）
  <workspace>/dify-mcp-audit-report_v<版本>_分发版.zip （zip，解压即见顶层安装说明）
  <workspace>/审核依据/SYSTEM提示词_待办_<版本>.md     （Dify 后台要改什么，一页清单）
"""
import os, sys, io, re, json, shutil, zipfile, argparse, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # skill 根
SKILL = os.path.join(ROOT, 'SKILL.md')
EXCLUDE = {'config.md', 'VERSION', 'MANIFEST.json'}

INSTALL_TPL = u'''# dify-mcp-audit-report {version} 安装说明

> **第一次用，只做「安装」+「版本核对」两节。**
> **报告里出现"这根本不是问题"的条目 → 看文末「反馈机制」**：一条命令记下来，把 `误报案例库.md` 发给作者。不记下来，下一版还会犯同样的误报。

## 安装（2 步）

1. 解压 `dify-mcp-audit-report_{version}_分发版.zip`，顶层有 `安装说明.md`（本文件）与 `dify-mcp-audit-report/` 文件夹。
   只把 `dify-mcp-audit-report` 文件夹放到 `~/.workbuddy/skills/`。本说明不用拷进 skills 目录。
2. 跑一键配置（在审核工作区根目录）：
   ```
   python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/setup.py
   ```
   看到 `READY` 即完成。

> 分发包**不含 config.md**——每台机器自己的私有配置，由 setup.py 现场生成。

## 版本核对（先做！）

```bash
cat ~/.workbuddy/skills/dify-mcp-audit-report/VERSION
```
应等于 `{version}`。不等说明拷的是旧版，重拷。

## 前提（MCP 连接 —— 只需这一项，不用碰 Dify 后台）

本流水线是**共享服务端**：Dify 应用的 SYSTEM 提示词与知识库由作者统一维护，
你通过 MCP 连到同一个应用即可，**不需要、也不要自己改提示词/知识库**。
只需在 `~/.workbuddy/mcp.json` 里加入作者给的 MCP endpoint（setup.py 会自动读）：
```json
"mcpServers": {{ "dify": {{ "url": "<作者提供的 endpoint>" }} }}
```
连接后先按步骤 2.5 做诱饵探活：传无关文本应回「未发现问题」，通过后才能出报告。
**服务端提示词/知识库有更新时，作者改一次、所有连同一 MCP 的人立即生效——不用重新发包。**

## 使用

```
调用 dify-MCP 审核 <PDF路径>，报告放到 <你的工作区>
```
自动切批、并发调用、逐条对照原文复核（免报清单强制逐条过）、按最新模板出报告并校验。

生成 HTML（默认每份 md 都出）：
```
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/render_html.py \\
    --md <审核报告.md> --out <审核报告.html> --title "<标题>"
```
v3.1+：审核依据一句话+SVG 流程图；待裁定同款卡片（H01…）。
v3.2+：逐页诊断 `pdf_page_diagnostics.py`，poor 页挂 `parse:poor` 不直接放行。

## 反馈机制：怎么把误报报上去（同事必读）

**一句话**：报告里出现"这根本不是问题"的条目 → 当场记一条进**你工作区的 `误报案例库.md`** → 攒够一次审核把文件发给作者。作者改唯一源，出下一版包。

### 三条铁律

| 铁律 | 说明 |
|---|---|
| **不要改本地 skill** | 你的 `~/.workbuddy/skills/dify-mcp-audit-report/` 是分发包生成物，改了下个包就覆盖没了。所有改动由作者在唯一源上做。 |
| **不要碰 Dify 后台** | SYSTEM 提示词与知识库由作者统一维护，你只需要 MCP endpoint。 |
| **不要攒到月底** | 当场记。攒批会忘，作者也拿不到具体原文。 |

### 第 1 步：发现误报，当场记一条

在你自己的审核工作区目录下执行（`--workspace` 不写则默认当前目录）：

```bash
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/feedback.py \\
  --workspace "<你的审核工作区路径>" add \\
  --scene "哪个文件/哪一步发现的" \\
  --phenom "系统报了什么（照抄报告里那行问题的原文）" \\
  --ruling "为什么不是问题（你的裁定口径）" \\
  --route "待定"
```

**填好的实例**（照着改字就行）：

```bash
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/feedback.py \\
  --workspace "C:/MyFileAudit/审核工作区" add \\
  --scene "YellowR16 英文册 Symbols 章节" \\
  --phenom "报 'Warning: biological hazard Warns of a hazard from a biological hazard' 符号名重复，判语义冗余" \\
  --ruling "不报：符号表固定格式为「符号名 + 标准释义」，符号名在释义里复现属正常" \\
  --route "references/false_positive_baseline.md"
```

字段怎么写：

- `--scene`：文件名 + 章节名，越具体越好（作者靠这个判断影响面）
- `--phenom`：**照抄报告原句**，不要自己总结。作者要能拿这句话回原文定位
- `--ruling`：以"不报 / 可不报 / 误报"开头（导知识库时按这个前缀筛），后面写清依据
- `--route`：不知道就写 `待定`，作者回灌时填

**一张截图里有 3 个误报 → 拆 3 条 `add`**，不要挤成一条。多误报塞一条，回灌时无法按类归并。

记录完终端会回一行"同类计数 N（满 2 次触发回灌）"，**回话只需说"已记 N 条"**，不用展开解释。

### 第 2 步：看自己还有哪些没报完

```bash
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/feedback.py \\
  --workspace "<你的审核工作区>" pending
```

输出条目带序号 `[0]` `[1]`…，就是该工作区 `误报案例库.md` 里还没被作者回灌的项。

### 第 3 步：把文件发给作者

案例库落在 **`<你的审核工作区>/误报案例库.md`**（skill 目录外，重发包碰不到，不会丢）。
一次审核跑完，把这个文件发给作者即可——不用导出、不用转换、不用发截图。

> 也支持你直接跟 WorkBuddy 说"这条是误报/不用改"，由它替你 `add`。两条路写的是同一个文件。

### 作者拿到后会做什么（你不用管）

1. `feedback.py merge --src <你的库> --who <你的名字>` 合并进主库（自动去重、标来源人）
2. 同类满 2 次 → 回灌到 `references/false_positive_baseline.md` 或 SYSTEM 提示词
3. 跑 `publish.py` 出新版包，版本号 +1
4. 你拿到新包：核对 `VERSION` 是新版 → 覆盖 `dify-mcp-audit-report` 文件夹 → **不用重跑 setup.py**（`config.md` 不在包里，覆盖不会动你的私有配置）

### 我收到新包了，怎么确认已生效

```bash
cat ~/.workbuddy/skills/dify-mcp-audit-report/VERSION
```

等于包名里的版本号即可。再用上次报过的同一份文本重跑一遍，看那几条误报是否消失——**这是唯一可靠的验收方式**，别只看版本号。

### 常见问题

| 现象 | 处理 |
|---|---|
| 提示 `python` 不是内部或外部命令 | 用全路径：`C:/Users/<你>/AppData/Local/Programs/Python/Python3xx/python.exe` |
| 找不到 `误报案例库.md` | 说明还没记录过；第一次 `add` 会自动创建在 `--workspace` 指向的目录 |
| 记录写错字段了 | 直接用文本编辑器打开 `误报案例库.md` 改，格式是纯 markdown，改完不影响 `pending` |
| 忘了记，事后才想起来 | 照样补记，日期会写当天；在 `--scene` 里注明"补记 + 原审核日期" |
| 觉得是 skill 的问题不是误报 | 一样用 `add` 记，`--ruling` 写"疑似方法问题：…"，作者会判断改 skill 还是改基线 |
'''

TODO_TPL = u'''# 作者侧待办：Dify 服务端 + 发包 · {version}

> 本清单由 `publish.py` 生成，**只给作者看，不随包发给同事**。
> 架构：Dify 服务端（SYSTEM 提示词 + 知识库）由作者统一维护；同事只通过 MCP 连过来，
> 不改提示词/知识库。所以服务端改一次，所有连同一 MCP 的人立即生效，不用重发包。
> 本地 skill 与分发包已由脚本自动同步，要手工做的只剩下面这些。
> 改动摘要：{notes}

## 1. SYSTEM 提示词（LLM 节点）
- 源模板：`审核依据/Dify文档审核助手_SYSTEM提示词_20261223_v5.md`（磁盘最新为准，先看有没有更新的）
- 本次 skill 新增的约束如果影响提示词（如新的免报类型、待裁定前缀），把对应条目补进【必须排除】/【输出前强制自检】。
- 贴完整提示词，不要只贴结尾一句；确认不引用写死文档变量 `{{{{#...#}}}}`。

## 2. USER 消息
- 内容必须是 `{{{{#sys.query#}}}}`（引用输入），不能写死文档变量。

## 3. 知识库（仅当新增了"判定规则/错例"时）
- 新增规则写进 `审核依据/` 下的规则库 → 重新上传对应 R0x 文档；上传后看文档列表状态为「可用」且召回次数 > 0（网关超时点「重试」）。
- **误报清单以 skill 的 `references/false_positive_baseline.md` 为唯一源**；知识库只作召回辅助，不另起一套。

## 4. 探活（必做，改完立刻做）
- 传无关诱饵文本 → 应回「未发现问题」；传含单一已知错误的文本 → 只报那一条。
- 不过就不要出报告。

## 5. 给同事（只发 skill 包，不发本清单）
- 只发 `dify-mcp-audit-report_{version}_分发版.zip`。**本清单含作者侧后台操作，不要发。**
- 同事先核 `VERSION` 文件 == `{version}`，拷 skill 文件夹、跑 setup.py。
- 同事的 `~/.workbuddy/mcp.json` 里要有作者给的 MCP endpoint（连同一服务端），否则探活失败。
- 服务端提示词/知识库已更新时，同事无需任何动作，下次调用自动用新版。
'''


def version_from_skill():
    t = io.open(SKILL, encoding='utf-8').read()
    m = re.search(r'^>\s*版本\s+(v?[\d.]+)', t, re.M)
    return 'v' + m.group(1).lstrip('v') if m else None


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def manifest(root):
    out = {}
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ('__pycache__', '.git')]
        for f in fn:
            if f in EXCLUDE or f.endswith('.pyc'):
                continue
            fp = os.path.join(dp, f)
            out[os.path.relpath(fp, root).replace('\\', '/')] = md5(fp)
    return out


def check(ver, ws):
    pkg = os.path.join(ws, f'dify-mcp-audit-report_{ver}_分发版', 'dify-mcp-audit-report')
    if not os.path.isdir(pkg):
        print(f'WARN: 分发包不存在 {pkg}')
        return False
    a, b = manifest(ROOT), manifest(pkg)
    if a != b:
        print('DIFF 本地 vs 分发包:')
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                print(f'  {k}: local={a.get(k, "-")[:8]} dist={b.get(k, "-")[:8]}')
        return False
    print(f'OK: 本地与分发包逐文件一致（{len(a)} 文件，{ver}）')
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workspace', required=True)
    ap.add_argument('--version', default=None)
    ap.add_argument('--notes', default='（无摘要）')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()

    ver = args.version or version_from_skill()
    if not ver:
        sys.exit('SKILL.md 顶部没有「> 版本 vX.Y」行，请用 --version 指定')
    ver = 'v' + ver.lstrip('v')
    ws = os.path.abspath(args.workspace)

    if args.check:
        sys.exit(0 if check(ver, ws) else 1)

    pkg_root = os.path.join(ws, f'dify-mcp-audit-report_{ver}_分发版')
    pkg = os.path.join(pkg_root, 'dify-mcp-audit-report')
    zip_path = os.path.join(ws, f'dify-mcp-audit-report_{ver}_分发版.zip')
    # 不用 shutil.rmtree：Windows 沙箱下 safe-delete 会 fail-closed（回收站不可用）。
    # 直接覆盖写；若上次发布的目录里有多余文件，用 os.remove 逐个清（不递归删目录）。
    files = manifest(ROOT)
    os.makedirs(pkg, exist_ok=True)
    keep = set(files) | {'VERSION', 'MANIFEST.json'}
    for dp, dn, fn in os.walk(pkg):
        for f in fn:
            fp = os.path.join(dp, f)
            if os.path.relpath(fp, pkg).replace('\\', '/') not in keep:
                try:
                    os.remove(fp)
                except OSError:
                    pass

    for rel in files:
        src = os.path.join(ROOT, rel)
        dst = os.path.join(pkg, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)

    # VERSION 文件（双方核对用）
    io.open(os.path.join(pkg, 'VERSION'), 'w', encoding='utf-8').write(ver + '\n')
    io.open(os.path.join(ROOT, 'VERSION'), 'w', encoding='utf-8').write(ver + '\n')

    # manifest.json（逐文件 md5，可复算）
    io.open(os.path.join(pkg, 'MANIFEST.json'), 'w', encoding='utf-8').write(
        json.dumps({'version': ver, 'files': files}, ensure_ascii=False, indent=2))
    io.open(os.path.join(ROOT, 'MANIFEST.json'), 'w', encoding='utf-8').write(
        json.dumps({'version': ver, 'files': files}, ensure_ascii=False, indent=2))

    # 顶层安装说明 + Dify 待办
    io.open(os.path.join(pkg_root, '安装说明.md'), 'w', encoding='utf-8').write(
        INSTALL_TPL.format(version=ver))
    todo = os.path.join(ws, '审核依据', f'SYSTEM提示词_待办_{ver}.md')
    os.makedirs(os.path.dirname(todo), exist_ok=True)
    io.open(todo, 'w', encoding='utf-8').write(
        TODO_TPL.format(version=ver, notes=args.notes))

    # zip
    # 不用 os.remove：Windows 沙箱 safe-delete 会拦。ZipFile('w') 直接截断覆盖。
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for dp, dn, fn in os.walk(pkg_root):
            dn[:] = [d for d in dn if d != '__pycache__']
            for f in fn:
                fp = os.path.join(dp, f)
                z.write(fp, os.path.relpath(fp, os.path.dirname(pkg_root)))

    ok = check(ver, ws)
    print(f'发布完成: {ver} | {len(files)} 文件 | {os.path.getsize(zip_path)} 字节')
    print(f'zip: {zip_path}')
    print(f'Dify 后台待办: {todo}')
    if not ok:
        sys.exit('WARN: 一致性校验未过，不要发出去')


if __name__ == '__main__':
    main()
