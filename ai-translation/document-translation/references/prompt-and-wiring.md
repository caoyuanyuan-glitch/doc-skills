# 核心提示词与 MCP 接线（已实测验证）

## 1. 核心驱动提示词（就是 Dify MCP 工具自带的描述）

本 Skill 的驱动提示词**直接采用 `dify-translation-mcp` 工具描述里的那段原文**：

```text
你是专业技术文档翻译引擎，将用户输入的源语言技术文档翻译为目标语言。默认中译英；若用户输入中明确写了目标语言（如"译为日文""translate to German"），则按指定语言。只输出译文，不输出解释、注释或原文。
```

把这段放在每次调用 `query` 的**最前面**，用 `\n\n---\n\n` 与待译文本分隔。这是驱动翻译模式的关键。

## 2. MCP 工具

- 工具全名：`mcp__dify-translation-mcp__技术文档AI翻译测试`
- 参数：`{"query": string}`（必填），`additionalProperties: true`
- 定位方式：`ToolSearch`（关键词 `dify` / `技术文档AI翻译测试`）→ `DeferExecuteTool`
- 调用形式：`DeferExecuteTool({ toolName: "mcp__dify-translation-mcp__技术文档AI翻译测试", params: { query: "<提示词>\n\n---\n\n<待译文本>" } })`

## 3. 最重要的坑（实测结论）

| query 写法 | 返回 |
|---|---|
| 裸文本（只有待译内容，无提示词前缀） | ❌ 审核模式：`[语言质量]/[内容准确性]` 或 "未发现问题" |
| 提示词前缀 + 待译文本 | ✅ 纯译文 |
| 提示词前缀 + "请将以下内容译为日文：…" | ✅ 日文译文 |
| 提示词前缀 + 要求输出 pairs JSON | ✅ 严格 JSON |

**结论：每次调用都必须带第 1 节的提示词前缀**，否则会走审核模式返回意见而不是译文。

## 4. 四种 query 模板

### A. 纯文本翻译（默认中译英）
```
<第1节提示词全文>

---

<待译文本>
```

### B. 指定目标语言
```
<第1节提示词全文>

---

请将以下内容译为<目标语言>：
<待译文本>
```

### C. 双语 pairs JSON（供 bilingual_export.py 排版）
```
<第1节提示词全文>

---

请逐段翻译下列文本，只输出译文。输出严格的 JSON 对象：
{"pairs":[{"source":"原文段落","target":"译文段落"},...]}
source 逐字照抄原文，target 只放译文；保持段落数量与顺序；所有标题、表格表头、文本框与表格条目译文统一采用 Sentence case（仅首词及编号前缀后首个词首字母大写，其余全称词小写；Sentence case 仅适用于全称单词，缩略语与缩写词原样保留，如 MGISP-960、DNA、gDNA、PCR、μL、mL、Buffer CW1）；「目录」作为独立标题固定译为 Contents（不译作 Table of Contents），「注意事项」固定译为 Precautions，「生产地址」「地址」均译为 address（首字母大小写依出现位置而定）；只输出 JSON 本身，不要代码块、不要解释。

<待译文本（逐段）>
```

### D. 统计用 pairs JSON（含 tm_match，供 trans_statics.py 生成统计报告）
```
<第1节提示词全文>

---

请逐段翻译下列文本，只输出译文。输出严格的 JSON 对象：
{"pairs":[{"source":"原文段落","target":"译文段落","tm_match":true或false},...]}
source 逐字照抄原文，target 只放译文；若该段 100% 命中知识库记忆库则 tm_match 为 true，否则为 false；保持段落数量与顺序；所有标题、表格表头、文本框与表格条目译文统一采用 Sentence case（仅首词及编号前缀后首个词首字母大写，其余全称词小写；Sentence case 仅适用于全称单词，缩略语与缩写词原样保留，如 MGISP-960、DNA、gDNA、PCR、μL、mL、Buffer CW1）；「目录」作为独立标题固定译为 Contents（不译作 Table of Contents），「注意事项」固定译为 Precautions，「生产地址」「地址」均译为 address（首字母大小写依出现位置而定）；只输出 JSON 本身，不要代码块、不要解释。

<待译文本（逐段）>
```

实测结论：Dify 侧可按段落返回 `tm_match: true/false`；双语组装与统计报告**共用同一份 JSON**，无需重复调用。若某批返回代码块围栏需先去掉围栏再解析；某段缺 `tm_match` 字段时按 `false` 处理，并在结果中保存原始来源供核对。

## 5. 配置与依赖

- 配置：`~/.workbuddy/mcp.json` 中 `dify-translation-mcp`，endpoint 指向公司内网 Dify 服务（地址由维护人单独提供，不入库），需已启用。
- 知识库与 TM：由 Dify 应用侧统一维护，技能**不写死**具体知识库名称、TM 文件或数量。每次调用 MCP 时，由 Dify 侧按当前知识库内容自动检索匹配；知识库内容（含 TM 文件）由维护人逐步补充，技能无需改动。
- 本地脚本依赖：`python-docx`、`openpyxl`（`pip install python-docx openpyxl`）；PPTX 用标准库 zip/XML，无需 python-pptx。

## 6. 降级路径

若 MCP 不可用（未加载/网络不通）：本 Skill 不硬依赖在线服务，可提示用户启用 MCP 后再试；纯本地无法替代 Dify 模型，但 `scripts/` 的提取/排版能力仍可用于准备和组装语料。
