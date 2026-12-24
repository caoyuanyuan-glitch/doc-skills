# DITA / XLIFF / imeCMS 包翻译参考

从 `smart-doc-platform` 的 AI 翻译模块移植的两个独立脚本，配合 `dify-translation-mcp` 的翻译回调工作。两份脚本互补、不重叠：

| 脚本 | 处理对象 | 能力 |
|---|---|---|
| `scripts/dita_package.py` | `.dita` / `.ditamap` / `.xml` / `.json` | 标题属性翻译、语言字段切换、sourceLang 保护、conref 修复、zip 校验 |
| `scripts/xliff_package.py` | `.xlf` / `.xliff`（XLIFF 1.2 / 2.0） | `<source>` 提取、行内标签安全翻译、`<target>` 回填、既有 target 保留、zip 校验 |

imeCMS 包通常同时含 dita 与 xlf，两个脚本串起来用即可。翻译回调统一走 MCP（见 `prompt-and-wiring.md`）。

## 0. 统一翻译回调（关键）

两个脚本都要一个 `translate(text) -> str` 回调，内部调用 MCP 并带核心驱动提示词：

```python
import sys; sys.path.insert(0, "<skill>/scripts")
PROMPT = "你是专业技术文档翻译引擎，将用户输入的源语言技术文档翻译为目标语言。默认中译英；若用户输入中明确写了目标语言（如\"译为日文\"\"translate to German\"），则按指定语言。只输出译文，不输出解释、注释或原文。"

def translate(text: str) -> str:
    # 实际调用：DeferExecuteTool(
    #   toolName="mcp__dify-translation-mcp__技术文档AI翻译测试",
    #   params={"query": PROMPT + "\n\n---\n\n" + text})
    return call_mcp(PROMPT + "\n\n---\n\n" + text)
```

行内标签会以 `[[T0]]…[[/T0]]` / `[[S0]]` 占位符出现在 `text` 里；回调必须**逐字保留这些占位符**（实测 MCP 能原样保留），脚本据此还原 `<ph>/<g>` 等标签位置。

## 1. XLIFF 单文件 / 包

```python
import xliff_package as xp

data = open("messages.xlf", "rb").read()

# 只看可译文本
print(xp.collect_sources(data))

# 翻译写回（单文件）
out, orig, trans = xp.apply_translations(data, translate)
open("messages_out.xlf", "wb").write(out)

# zip 包内所有 .xlf/.xliff
res = xp.finalize(package_bytes, translate, source_bytes=package_bytes, verify=True)
# res["package"] 是 UTF-8 字节；res["stats"] = {members, segments, skipped}
# res["verified"] / res["failures"]
```

要点：
- 支持 XLIFF 1.2 / 2.0，带或不带命名空间（PTC megalink 无 xmlns 也支持）。
- 2.0 用 `<segment>`，1.2 用 `<trans-unit>`，自动识别。
- **已有非空 `<target>` 的单元不会被覆盖**（可重跑、保护人工译文）。
- 行内标签 `<ph>/<g>/<bpt>/…` 位置保真；DOCTTYPE 与 XML 声明保留。
- 2.0/1.2 之外的命名空间会报错，提示确认格式。

## 2. DITA / imeCMS 包

```python
import dita_package as dp

cfg = dp.load_config()
src = open("imecms_pack.zip", "rb").read()

def title_translate(text):     # 标题翻译，同样走 MCP
    return translate(text)

res = dp.finalize_package(
    src, title_translate, cfg=cfg,
    source_lang="zh-CN", target_lang="en-US",
    source_bytes=src, verify=True,
)
out = res["package"]
```

`dita_package.py` API（纯函数、bytes/dict/callback 进出）：

```
load_config(path=None) -> dict
collect_title_values(package_bytes, cfg=None) -> List[str]
apply_package_translations(package_bytes, title_map, cfg=None, ...) -> (bytes, dict)
fix_conrefs(package_bytes, cfg=None) -> (bytes, dict)
verify_package(source_bytes, output_bytes, cfg=None) -> (bool, list)
finalize_package(translated_bytes, title_translate, cfg=None, ..., verify=True) -> dict
```

默认配置 `scripts/dita_package_config.json`：

```json
{
  "source_lang": "zh-CN",
  "target_lang": "en-US",
  "language_attributes": ["xml:lang", "lang", "cms:lang", "iba_lang", "imeCMS:iba_lang"],
  "source_language_attributes": ["sourceLang", "cms:sourceLang", "iba_sourceLang"],
  "title_attributes": {
    "*.ditamap": ["navtitle", "cms:title"],
    "infotree.xml": ["productname", "name", "cms:title", "navtitle", "title"],
    "*.dita": ["cms:title"]
  },
  "json_title_keys": ["iba_title", "name"],
  "conref_attr": "conref",
  "conref_master_scheme": "com.imecms.doc.XMLDocumentMaster"
}
```

## 3. imeCMS 完整包（dita + xlf）推荐流程

两个脚本串联，各自处理自己的成员，互不影响：

```python
src = open("imecms_full.zip", "rb").read()

# 1) 先翻 DITA/JSON 部分（标题、语言字段、conref）
r1 = dp.finalize_package(src, title_translate, source_bytes=src, verify=True)
mid = r1["package"]

# 2) 再翻 XLIFF 部分（source -> target）
r2 = xp.finalize(mid, translate, source_bytes=mid, verify=True)
final = r2["package"]

open("imecms_full_out.zip", "wb").write(final)
```

- 用同一份 `translate` 回调（带核心驱动提示词）保证术语一致。
- 每步 `verify=True`，任一步 `verified=False` 要看 `failures`。
- 输出 `final` 是可回传平台的完整译文包（回传逻辑不在本 Skill 范围）。

## 4. 实测验证结果

- XLIFF 1.2 单文件：3 个 trans-unit，含 `<ph>` 行内标签的单元翻译后标签位置正确；已有 target 的单元保持原样。
- 行内标签：`请在 [[S0]]启动[[S1]] 前阅读说明书` → MCP 返回 `Read the user manual before [[S0]]starting[[S1]].`，脚本还原为 `<ph>start</ph>` 结构正确。
- imeCMS 包（dita + xlf + png + infotree.xml）：XLIFF pass 处理 1 个 xlf 成员 / 3 段，`verified=True`，zip 成员集合不变、PNG 原样保留。
- DITA 包：最小 imeCMS 包 `verify_package == True`（此前融合时已验证）。

## 5. 边界

- 支持：`.dita` `.ditamap` `.xml` `.json`（DITA 脚本）、`.xlf` `.xliff`（XLIFF 脚本）。
- 不支持：PDF（走 SKILL.md 场景 C：提取文本后翻译、输出 DOCX）；XLIFF 1.1 或非标准命名空间需先确认。
- conref 修复要求 topic 带根 `id="topic-..."` 与元素 `id`。
