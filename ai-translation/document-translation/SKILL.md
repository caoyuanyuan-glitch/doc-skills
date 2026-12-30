---
name: document-translation
description: 用 dify-translation-mcp 做文档翻译的专注工作流。以该 MCP 工具自带描述为驱动提示词（"你是专业技术文档翻译引擎…只输出译文"），支持三类场景：(1) 普通文档 docx/xlsx/pptx/txt/md 提取段落、逐段翻译、组装成同格式译文或双语对照；(2) PDF 文档提取文本后翻译、输出 DOCX 纯译文或双语对照；(3) DITA / XLIFF / imeCMS 包（含 .dita/.ditamap/.xml/.json 与 .xlf/.xliff）的结构保真翻译，含标题属性、语言字段、conref 修复、XLIFF target 回填与校验。翻译完成后自动生成 HTML 统计报告（正规表格、看板卡片、条形图与 SVG 饼图）与统计 JSON（总字数、TM 匹配、文档内重复、同批次跨文档重复、AI 翻译净额及百分比，含可视化图表，输出到工作区 TransStatics 文件夹；支持多份统计人工汇总）；原文件放工作区 Source 文件夹、译文放 Target 文件夹。当用户要求翻译文档（含 PDF）、把文档做成中英双语、翻译 DITA/xlf/imeCMS 包，或提到用 dify-translation-mcp 翻译时使用本 Skill。
agent_created: true
---

> 版本 v1.0.15 (2026-12-30)

# 文档翻译（dify-translation-mcp 驱动）

## ⭐ 工作区目录约定（在原文件所在目录下建「翻译工作区」）

> 本包**不写死任何本机绝对路径**。其他使用者翻译时，按原文件所在目录就地创建工作区：

```text
<原文件所在目录>/
├── 原文件.docx / 原文件.xlsx ...
└── 翻译工作区/
    ├── Source/        待翻译原文件（复制入内；不移动、不删除原文件）
    ├── Target/        输出的译文（纯译文 / 双语对照 / 译文包，与原文件同格式；PDF 例外输出 DOCX）
    └── TransStatics/  输出的 HTML 统计报告（正规表格 + 看板卡片 + 条形图 + SVG 饼图）与 *_统计.json
```

- **自动建目录**：若尚无工作区，助手在原文件所在目录下依次创建 `翻译工作区/`、`Source/`、`Target/`、`TransStatics/`，并把待译原文件复制进 `Source/`（原文件保留不动）。可直接调用 `python scripts/trans_statics.py --init-workspace "<原文件路径>"` 创建并打印路径。
- **命名以 `Source`、`Target`、`TransStatics` 为准**：新建目录一律使用这三个名称（首字母大写）；若工作区已存在小写 `source` 等大小写变体则按原名复用，不重复建第二个同名目录。
- **输入**：用户把待翻译原文件放入 `Source/`（或在对话中给出原文件路径，由助手复制入内）。
- **输出译文**：一律写入同级 `Target/`，文件名沿用原文件命名规则（如 `<源文件名>_en-US.docx`、`<源文件名>_原文-译文.xlsx`）。
- **输出统计报告**：一律写入同级 `TransStatics/`，不写在 `Source/` 或 `Target/` 里。
- 若用户直接粘贴文本、或已明确指定其他工作区目录，则按用户指定执行；未指定且原文件不在工作区内时，按上述规则就地建工作区。

## Overview

这是一个**专注文档翻译**的用户级 Skill。核心机制：以 `dify-translation-mcp` 工具描述里的那段提示词作为驱动 prompt，拼在每次调用的 `query` 前面，把文档提取成段落、逐段翻译、再组装成译文或双语文件。

三大场景 + 统一统计步骤：

**A. 普通文档 / 文本**（docx/xlsx/pptx/txt/md）：三段式流水线
1. **提取** `scripts/extract_segments.py`：文档 → 段落 JSON；
2. **翻译**：每段调用 Dify MCP（提示词前缀 + 段落）→ 译文 / pairs JSON；
3. **组装** `scripts/bilingual_export.py`：pairs JSON → 双语 docx/xlsx/pptx/txt/md；
4. **统计** `scripts/trans_statics.py`：带 `tm_match` 的 pairs JSON → 工作区 `TransStatics/` 下的 HTML 统计报告。

**C. PDF 文档**（.pdf）：提取 + 翻译 + 输出 DOCX
1. **提取**：用 `workbuddy-pdf` 读取 PDF 文本（`-f md` 或 `-f md-plain`；可按 `-f txt` 交叉核对）；
2. **翻译**：按核心驱动提示词调用 Dify MCP，得到段落译文 / pairs JSON；
3. **组装**：用 `python-docx` 生成 DOCX（纯译文按原文编号逐段写入；双语对照用「原文 + 换行 + 译文」）；
4. **统计**：同场景 A 第 4 步。
> ⚠️ 当前环境不支持生成 PDF，因此 PDF 是「输出格式与原文件相同」规则的**唯一例外**：**PDF 输入固定输出 DOCX**，不输出 PDF、也不降级为 txt/md。

**B. 结构化包**（DITA / XLIFF / imeCMS）：两个互补脚本，串起来覆盖完整包
1. `scripts/dita_package.py`：`.dita/.ditamap/.xml/.json` 的标题属性、语言字段、conref 修复；
2. `scripts/xliff_package.py`：`.xlf/.xliff`（XLIFF 1.2/2.0）的 `<source>`→`<target>` 行内标签安全回填；
3. 两者用同一个 MCP 翻译回调，各自 verify，输出完整译文包（回传平台不在本 Skill 范围）；
4. 记录每段 `source` 与 `tm_match` 后同样可生成统计报告。

## ⭐ 术语与翻译记忆库（TM）：统一由 Dify 知识库维护

> **本 Skill 不读取、不配置任何本地 TM / 语料文件。** 翻译记忆库与术语资料由专人统一维护在 Dify 应用侧的知识库中；技能只负责按核心驱动提示词调用 MCP，知识库的命中与术语一致性由 Dify 服务端保障。

- 使用者**无需**配置本地 TM 路径、无需安装 `openpyxl` 读库、无需关心 TM 文件格式。
- **不写死要调用的 TM**：技能不指定、不列举、不绑定任何具体 TM 文件或知识库名。每次翻译只按核心驱动提示词调用 MCP，由 Dify 侧对知识库中**当前已上传的全部 TM** 自动检索匹配。
- 知识库当前可能只上传了一部分 TM，后续由维护人陆续补充；技能无需任何改动即可自动用上新增 TM。
- 译文术语与历史译法不一致时，联系知识库维护人更新 Dify 知识库，不要改本 Skill 或本地文件。
- 本 Skill 对每一次翻译都直接走 MCP，不再做本地精确/模糊匹配分流。

## 工作流决策树

0. **任何翻译任务**：按「核心驱动提示词」调用 MCP 完成翻译；术语一致性由 Dify 知识库在服务端保障。
1. **普通文本 / docx/xlsx/pptx/txt/md？** → 场景 A（步骤 1~3）；每段调 `mcp__dify-translation-mcp__技术文档AI翻译测试`。
2. **PDF？** → 场景 C：`workbuddy-pdf` 提取文本 → MCP 翻译 → 输出 DOCX（纯译文或双语对照）。
3. **DITA / XLIFF / imeCMS 包？** → 场景 B（步骤 B1~B2），`dita_package.py` + `xliff_package.py` 串联，详见 `references/dita-xlf-reference.md`。
4. **要双语 docx/xlsx/pptx/txt/md？** → MCP 输出 pairs JSON → `scripts/bilingual_export.py`；PDF 来源的双语直接用 python-docx 组装。
5. **术语 / 规则核对？** → 联系知识库维护人；`references/prompt-and-wiring.md` 可供参考。技能不写死具体知识库名或 TM 清单，由 Dify 侧按当前知识库检索。
6. **MCP 不可用？** → 提示用户启用连接器后再试；本地脚本仅用于准备/组装，不能替代 Dify 模型。
7. **翻译完成后？** → 译文写入工作区 `Target/`，并默认执行「步骤 4：统计报告」，输出 HTML 报告到工作区 `TransStatics/` 文件夹。

## MCP 绑定声明（本 Skill 依赖的唯一外部能力）

本 Skill **强绑定**到用户级 MCP server `dify-translation-mcp`，不依赖任何其它 MCP/连接器。

| 项 | 值 |
|---|---|
| MCP server（连接器中显示名） | `dify-translation-mcp` |
| 配置文件 | `~/.workbuddy/mcp.json` → `mcpServers.dify-translation-mcp` |
| 调用的工具 | `mcp__dify-translation-mcp__技术文档AI翻译测试`（工具描述即本 Skill 的驱动提示词） |
| 启用位置 | 左下角「+」→ **连接器** →（若未开）管理连接器 → 信任/启用 `dify-translation-mcp` |
| 本 Skill 的入口 | 左下角「+」→ **技能** → `document-translation`（**不是**连接器入口） |

关系说明：
- **技能入口 ≠ 连接器入口**。连接器中启用 `dify-translation-mcp` 是让本 Skill 能调用翻译工具；技能入口才是选用本 Skill 的地方。
- 本 Skill 是唯一保留的翻译类 Skill，绑定唯一的翻译 MCP `dify-translation-mcp`。

## 何时使用

- 翻译一份 docx/xlsx/pptx/txt/md 文档；
- 翻译一份 PDF 文档（译文以 DOCX 交付）；
- 把文档做成中英双语对照（原文+译文同页/同格）；
- 翻译 DITA / XLIFF / imeCMS 包（含 .dita/.ditamap/.xml/.json/.xlf/.xliff），输出完整译文包供回传；
- 明确要求"用 dify-translation-mcp 翻译"。

## 核心驱动提示词（务必原样使用）

```
你是专业技术文档翻译引擎，将用户输入的源语言技术文档翻译为目标语言。默认中译英；若用户输入中明确写了目标语言（如"译为日文""translate to German"），则按指定语言。只输出译文，不输出解释、注释或原文。
```

**这是本 Skill 的灵魂**：每次调用 MCP 都必须把这段放在 `query` 最前面，用 `\n\n---\n\n` 与待译文本分隔。

> ⚠️ 最大的坑（实测）：`query` 只放裸文本、不带这段提示词 → Dify 应用走**审核模式**，返回 `[语言质量]/[内容准确性]` 或"未发现问题"，**不是译文**。带上提示词前缀才是纯译文。中译英、英译中、译为日文、pairs JSON 全部实测通过。

## MCP 工具

- 工具全名：`mcp__dify-translation-mcp__技术文档AI翻译测试`
- 参数：`{"query": string}`（必填）
- 调用：`ToolSearch`（关键词 `dify` / `技术文档AI翻译测试`）定位 → `DeferExecuteTool` 传 `{"query": "..."}`。
- 配置：`~/.workbuddy/mcp.json` 中 `dify-translation-mcp` 需已启用。
- 详细接线、四种 query 模板、验证记录见 `references/prompt-and-wiring.md`。

## 工作流

### 步骤 1：提取段落

```bash
python scripts/extract_segments.py <源文件> -o segments.json
```

输出：`{"source_file": "...", "segments": ["段落1", "段落2", ...]}`。支持 docx / xlsx / pptx / txt / md；docx 遍历 `word/document.xml` 与页眉页脚的全部 `w:p`，覆盖正文、表格、**文本框 `w:txbxContent`** 和页眉页脚，且与双语/纯译文组装脚本使用相同的段落识别逻辑。依赖 `python-docx`、`openpyxl`（缺失先 `pip install python-docx openpyxl`）；PPTX 走 zip/XML 无需 python-pptx。

### 步骤 2：逐段翻译

对 `segments.json` 里的每一段，用下面的 query 调 MCP：

```
<核心驱动提示词>

---

<该段文本>
```

- 指定目标语言时，在分隔符后加一句"请将以下内容译为<目标语言>："。
- 要双语文件或生成统计报告时，用 pairs JSON 模板（见 `references/prompt-and-wiring.md` 第 4 节 C / D），让 MCP 一次返回 `{"pairs":[{"source","target","tm_match"},...]}`；source 逐字照抄、target 只放译文、段落数一致、`tm_match` 为该段是否 100% 命中知识库记忆库（true/false，由 Dify 侧标注）。
- **⭐ 标题大小写规则（Sentence case）**：所有标题（文档标题、章节标题、表题、图题、目录项、居中短标题）的英文译文统一采用 **Sentence case**——仅首词及编号前缀（如 `Chapter 1`、`Table 1-1`、`1.1`）后首个词首字母大写，其余普通词小写；专有名词、产品型号、试剂名与缩写保持原大小写（如 `MGISP-960`、`DNA`、`PCR`、`Buffer CW1`、`CWBIO`）。模板 C / D 已内置该要求；组装阶段 `bilingual_export.py` 与 `docx_replace.py` 还会用 `scripts/title_case.py` 按源文档标题样式自动兜底规整，确保一致。

### 步骤 3：组装输出

> **⭐ 输出格式与原文件保持一致**（文本翻译场景通用规则）：`docx → docx`、`xlsx → xlsx`、`pptx → pptx`、`txt → txt`、`md → md`。纯译文与双语对照都要沿用原文件类型，并保留原有的段落/单元格结构、合并单元格、样式与排版；**不要**把 xlsx/docx 之类另存为 txt/md，也不要用空白新文档丢失原格式。

- **纯译文**：以原文件为模板，把可译文本逐个替换为对应译文，保留格式与位置；输出扩展名与原文件相同。
  - **docx 必须用 `scripts/docx_replace.py`**（不要手写替换逻辑）：

```bash
python scripts/docx_replace.py <源文件.docx> pairs.json --lang en -o <输出文件.docx>
```

  - 该脚本与 `extract_segments.py` 覆盖范围严格一致（正文、表格、**文本框 `w:txbxContent`**、页眉页脚），原位替换 run 文本保留结构与样式，并正确写入 `xml:space="preserve"` 防止 run 边界空格被 Word 吞掉导致单词粘连。
  - xlsx 用 openpyxl 原位替换单元格值、pptx 在 XML/zip 层原位替换 `<a:t>`、txt/md 按顺序写回。
- **双语对照**：把 MCP 返回的 pairs 连同 `order` 写成 JSON，交给脚本：

```bash
python scripts/bilingual_export.py <源文件> pairs.json --order source --lang en -o <输出文件>
```

脚本支持 `{"order":"source","pairs":[...]}` 对象格式；`--lang` 用于 DOCX 编号本地化；输出 docx/xlsx/pptx/txt/md 保留原格式与位置。txt/md 双语按行交错输出「原文行 + 译文行」（`--order target` 则译文在前），保留空行，md 保留行首 `#`、`>`、`-`、`1.` 等标记，输出 `<源文件名>_原文-译文.txt/.md`（同格式）。
- **译文输出位置**：一律写入工作区同级 `Target/`（不存在则自动创建），不覆盖 `Source/` 中的原文件。

### 步骤 4：统计报告（默认输出，写入 TransStatics 文件夹）

每次文本或文档翻译完成后，把带 `tm_match` 的 pairs 保存为 JSON，并调用统计脚本生成 HTML 报告：

```bash
python scripts/trans_statics.py <pairs.json> --workspace-dir "<工作区根目录>" --submitter "<提交者标识>"
# 或：--source-dir "<工作区根目录>/Source"（自动推导同级 TransStatics）
```

- **输入 JSON 形态**：
  - 单文档：`{"document":"文件名.docx","pairs":[{"source":"原文","target":"译文","tm_match":true}, ...]}`
  - 多文档：`{"documents":[{"document":"A.docx","pairs":[...]},{"document":"B.pdf","pairs":[...]}]}`
  - 纯 pairs 数组：`[{"source":...,"target":...,"tm_match":...}, ...]`（可用 `--name` 指定报告名）
- **输出位置**：`<原文件所在目录>/翻译工作区/TransStatics/`（即 `Source/` 的同级目录；不存在则自动创建）。也可传 `--stat-dir` 直接指定目录。每次生成两份文件：
  - `<报告名>.html`：可视化统计报告（自包含 HTML，正规 `<table>` 表格 + 看板卡片 + CSS 条形图 + 内联 SVG 饼图；**不使用 `|` 分隔的 md 表格**，浏览器直接打开即可查看）；
  - `<报告名>_统计.json`：机器可读统计结果（`document-translation.stats/v1`），供 TM 维护人人工汇总或未来服务端上报。
  - 单文档命名：`<源文件名>_统计报告.html`；纯文本/无文档名时用 `--name` 指定或按时间戳命名。
  - 多文档命名：`批量翻译统计报告_<YYYYMMDD_HHMMSS>.html`。
- **统计口径**（四类互斥，合计 = 总字数；优先级 `TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译（净）`）：
  - 按**源文本**计字数，CJK 字符逐字计 1，连续英文单词/数字串计 1，空白与标点不计；
  - **TM 匹配字数**：`tm_match=true` 的段落字数（Dify 侧标注的 100% 知识库记忆库命中；未返回该字段按 `false` 处理）；
  - **文档内重复字数**：非 TM 段落中，source 规范化后与本文更早段落完全相同的重复出现部分（首次不计，后续每次计）；
  - **跨文档重复字数**：非 TM、非文档内重复的段落中，source 规范化后与同批次其他文档完全相同的重复出现部分（以首次出现的文档为准）；
  - **AI 翻译字数（净）**：其余段落字数；另附「两分法对照」：TM 匹配 vs 非 TM（AI 翻译 + 两类重复）。
- **报告内容**：
  1. 单次翻译**总字数、TM 匹配字数、文档内重复字数、跨文档重复字数、AI 翻译字数（净）及各自百分比**；
  2. 多文档时：**先总计所有文档**，**再按文档分别统计**各文档的四类字数、百分比与图示。
- **重复判定边界**：规范化为去首尾空白 + 折叠连续空白、区分大小写；仅基于源文本、仅在同一使用者的同一批次内判定，不跨批次、不跨使用者。
- **版本自检**：统计报告一律为 `.html`；若产出了 `.md`（带 `|` 分隔表格），说明未执行 v1.0.6+ 的 `scripts/trans_statics.py`（常见于误用本地旧版 skill 或手写报告），必须先从 GitHub 同步最新版并核对 `VERSION`，再重跑统计脚本。
- 双语文件和统计报告**共用同一份带 `tm_match` 的 pairs JSON**，无需重复调用 MCP。

### 场景 C：PDF 文档翻译（输出 DOCX）

1. **提取文本**：用 `workbuddy-pdf` 技能读取 PDF 内容，输出到临时工作目录：

```bash
sh "<workbuddy-pdf>/scripts/run.sh" "<源文件>.pdf" "<workdir>/content.md" -f md -q
```
- 检查退出码与日志，逐页留意正文过少/乱码/缺失表格；必要时用 `-f md-plain` 或 `-f txt` 交叉核对，扫描页需 OCR 引擎。
- 按页/段落整理待译文本，保留原有编号（如 `1.` `2.`）。

2. **翻译**：用核心驱动提示词 + pairs JSON 模板（见 `references/prompt-and-wiring.md` 第 4 节 C）调用 MCP，一次取回 `{"pairs":[...]}`；若 MCP 返回代码块围栏，去掉围栏再解析 JSON。

3. **组装 DOCX**（唯一输出格式，不生成 PDF）：
- **纯译文**：`python-docx` 新建文档，按原文顺序逐段写入译文，保留 `1.` `2.` 等编号。
- **双语对照**：每个段落写「原文 + 换行 + 译文」，开启自动换行。
- 命名：`<源文件名>_en-US.docx`（纯译文）或 `<源文件名>_原文-译文.docx`（双语）；写入工作区 `Target/`。
- 校验：段落数与源文件一致、无中文残留（纯译文）。

### 场景 B：DITA / XLIFF / imeCMS 包翻译

用同一个 MCP 翻译回调（带核心驱动提示词），把两个脚本串联。imeCMS 包通常 dita 与 xlf 混在一个 zip 里，两脚本互补处理各自成员。

**B1. 构造翻译回调**（两个脚本共用）：

```python
import sys; sys.path.insert(0, "<skill>/scripts")
import dita_package as dp, xliff_package as xp
PROMPT = "你是专业技术文档翻译引擎，将用户输入的源语言技术文档翻译为目标语言。默认中译英；若用户输入中明确写了目标语言（如\"译为日文\"\"translate to German\"），则按指定语言。只输出译文，不输出解释、注释或原文。"
def translate(text):
    return call_mcp(PROMPT + "\n\n---\n\n" + text)  # DeferExecuteTool 调 MCP
```

**B2. 串联翻译并校验**：

```python
src = open("imecms_full.zip", "rb").read()
r1 = dp.finalize_package(src, translate, source_bytes=src, verify=True)   # dita/xml/json
r2 = xp.finalize(r1["package"], translate, source_bytes=r1["package"], verify=True)  # xlf/xliff
open("out.zip", "wb").write(r2["package"])  # 完整译文包，供回传平台
```

- 单文件 xlf 用 `xp.apply_translations(bytes, translate)`；单 DITA 包用 `dp.finalize_package`。
- 行内标签 `[[T0]]…[[/T0]] / [[S0]]` 必须在回调中逐字保留（MCP 实测可保留）。
- 已有非空 `<target>` 不会被覆盖（保护人工译文、可重跑）。
- 每步检查 `verified` / `failures`；回传平台不在本 Skill 范围。
- 完整细节、API 签名、配置、实测记录见 `references/dita-xlf-reference.md`。

## 关键约束

- **每次调用都带核心驱动提示词前缀**（否则走审核模式，这是最常见的错误）。
- 待译段落要与提取结果逐字一致，否则 `bilingual_export.py` / `docx_replace.py` 无法匹配 source→target。
- 不要求 LLM 直接输出双语正文；双语排版交给脚本。
- **DOCX 文本框必须纳入翻译**：提取和组装一律走 `extract_segments.py` + `docx_replace.py` / `bilingual_export.py` 的 XML 级遍历，不得仅用 `doc.paragraphs` / `doc.tables` 导致 `w:txbxContent` 文本框漏译；写入 `w:t` 时对首尾空白必须设置 `xml:space="preserve"`，防止 Word 吞掉 run 边界空格造成单词粘连。
- **标题、表头、文本框与表格条目统一 Sentence case**：标题类、表格表头（含首行与 `w:tblHeader` 重复表头行）、`w:txbxContent` 文本框条目与 `w:tc` 表格单元格条目译文，按 `scripts/title_case.py` 与模板 C / D 要求采用句首大写样式；Sentence case 仅作用于全称单词，缩略语与缩写词（全大写缩写、内部大写缩写、型号/货号、单位符号，如 `DNA`、`gDNA`、`PCR`、`μL`、`mL`、`MGISP-960`）一律原样保留，不得输出 Title Case 标题或表头；数量条目如 `8 boxes`、`3 plates`、`1 sheet` 不因数字开头而误大写。
- **双语段前分页去重**：`bilingual_export.py` 为译文克隆段显式设置 `w:pageBreakBefore w:val="0"`，避免源标题样式的段前分页在译文段上重复触发，造成中文标题独占一页且下方空白；原文件中文标题的分页保留不变。
- **双语编号保真**：译文克隆段显式写 `<w:numPr><w:ilvl w:val="0"/><w:numId w:val="0"/></w:numPr>` 覆盖样式自带编号，避免章节与操作步骤编号翻倍；对于多个 `w:num` 共用同一数字型 `w:abstractNumId` 的列表，`bilingual_export.py` 的 `_materialize_shared_numbering()` 按 Word 共享计数器规则把编号固化为字面文本（空编号锚点段若源段含 `<w:vanish/>` 则同步隐藏该 run，转 PDF 不显示），保证 Word 与预览编辑器编号一致。
- **固定译法**：「目录」作为独立标题固定译为 `Contents`（不译作 `Table of Contents`）；「注意事项」固定译为 `Precautions`；「生产地址」「地址」均译为 `address`，首字母大小写依出现位置而定（句首或 `:`/`：`/`.`/`;` 之后为 `Address`，句中为 `address`）。由 `scripts/title_case.py` 的 `FIXED_TERMS` / `TERM_TRANSLATIONS` 在组装阶段兜底，模板 C / D 同步要求。
- **输出文件格式与原文件相同**，且保留原结构与排版（纯译文与双语对照均适用）。**唯一例外：PDF 输入固定输出 DOCX**（当前环境不支持生成 PDF，也不降级为 txt/md）。
- 术语 / 翻译记忆库由 Dify 知识库统一维护，知识库有更新时译文随之更新，不写死在提示词里。
- **工作区三目录**：在原文件所在目录下建 `翻译工作区/{Source,Target,TransStatics}`，名称以此为准；原文件取 `Source/`，译文统一写 `Target/`，统计报告统一写 `TransStatics/`；已存在的小写 `source` 按原名复用，不重复建目录；不写死绝对路径，不移动或删除原文件。
- **每次翻译默认生成 HTML 统计报告与统计 JSON**：带 `tm_match` 的 pairs JSON → `scripts/trans_statics.py` → `<工作区根>/TransStatics/*.html` 与 `*_统计.json`，四类互斥统计（TM / 文档内重复 / 跨文档重复 / AI 净额），多文档先总计再分文档统计；用户明确不需要时可跳过。
- **跨使用者数据边界**：助手只能统计本会话本次翻译，无法获取其他使用者的翻译或匹配数据；跨使用者汇总需由 TM 维护人用 `scripts/stat_aggregate.py` 做人工汇总，或由维护方建设服务端统计（见 `references/stats-reporting.md`）。公开包不内置内网地址、不自动外发数据。
- 数字、型号、单位、URL、产品名、占位符原样保留（详见 `references/prompt-and-wiring.md` 与同目录相关知识库）。
- 结构化包场景：行内标签占位符逐字保留；已有 target/人工译文不覆盖；每步 verify 通过后输出。

## Resources

- `references/prompt-and-wiring.md`：核心提示词、MCP 工具、四种 query 模板、实测验证表、配置与降级。
- `references/dita-xlf-reference.md`：DITA/XLIFF/imeCMS 包翻译 API、回调、配置、串联流程与实测记录。
- `scripts/extract_segments.py`：文档 → 段落 JSON。
- `scripts/bilingual_export.py`：pairs JSON → 双语 docx/xlsx/pptx/txt/md。
- `scripts/docx_replace.py`：pairs JSON → DOCX 纯译文原位替换（含文本框/页眉页脚，保留格式与空格）。
- `scripts/title_case.py`：标题 Sentence case 识别与规范化组件（由组装脚本自动调用）。
- `scripts/trans_statics.py`：带 `tm_match` 的 pairs JSON → `TransStatics/*.html` 统计报告 + `*_统计.json`（含 TM / 文档内重复 / 跨文档重复 / AI 净额与可视化图表）。
- `scripts/stat_html.py`：HTML 报告渲染组件（表格、看板卡片、条形图、SVG 饼图），由统计与汇总脚本共用。
- `scripts/stat_aggregate.py`：TM 维护人把多份 `*_统计.json` 合并成 HTML 汇总报告（人工汇总）。
- `references/stats-reporting.md`：统计口径、人工汇总流程与服务端统计接入约定（不含内网地址）。
- `scripts/dita_package.py`：DITA/imeCMS 包纯函数服务。
- `scripts/xliff_package.py`：XLIFF 1.2/2.0 纯函数服务（行内标签安全、target 回填、zip 校验）。
- `scripts/dita_package_config.json`：DITA 字段映射默认配置。
