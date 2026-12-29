# 变更记录

> 每次修改写一行：版本 / 日期 / 改了什么 / 触发原因。

- **v1.0.10** (2026-12-29) — 补齐 `.txt` / `.md` 格式的双语对照导出：`scripts/bilingual_export.py` 新增 `build_text()`，按行交错输出「原文行 + 译文行」（`--order target` 则译文在前），保留空行与 Markdown 行首 `#`、`>`、`-`、`1.` 等标记，输出同格式 `<源文件名>_原文-译文.txt/.md`，与 `extract_segments.py` 的 txt/md 提取能力对齐；`SKILL.md` 同步修正原先「仅支持双语 docx/xlsx/pptx」的实现缺口。触发：用户要求重新检查 txt/md 是否也能输出双语对照，核查发现 SKILL/SOP 已宣称支持但脚本实际报 unsupported format。
- **v1.0.9** (2026-12-29) — 统一工作区目录命名，严格以 `Source`、`Target`、`TransStatics` 为准：`scripts/trans_statics.py` 的 `ensure_workspace()` 新建目录默认由小写 `source` 改为大写 `Source`（已存在小写 `source` 等大小写变体仍按原名复用，不重复建目录）；`SKILL.md`、`安装说明.md`、仓库 README 与两份 SOP 全部统一为 `Source/`、`Target/`、`TransStatics/`，并明确首次翻译时由助手在原文件所在目录下自动创建「翻译工作区」及这三个子目录。触发：用户要求核查其他用户使用时是否自动在原文件路径下创建工作区，且目录名称以 `Source`、`Target`、`TransStatics` 为准。
- **v1.0.8** (2026-12-24) — 加固免安装口令与版本自检，解决「别人用后仍出 md 统计报告」：README 与详细使用 SOP 的首次口令明确「不要使用本地已安装的旧版 skill、不要手写统计报告，报告一律由最新版 `scripts/trans_statics.py` 生成 HTML（.html）」；`SKILL.md` 步骤 4 增加版本自检（出现 `.md` 即判定未跑 v1.0.6+ 脚本，需重新同步 GitHub 并重跑）；`安装说明.md` 与 `references/stats-reporting.md` 新增 md 报告排查小节；详细 SOP FAQ 增补对应条目。触发：其他使用者反馈输出了 md 统计报告，经核查远端与交付包均为 v1.0.7（仅输出 html），系未同步到最新版或手写报告所致。
- **v1.0.7** (2026-12-24) — 明确其他使用者的目录创建逻辑：在原文件所在目录下依次创建「翻译工作区」，其下建 `source/`、`Target/`、`TransStatics/`；`trans_statics.py` 新增 `--init-workspace <原文件路径>` 与 `ensure_workspace()` 自动建目录并大小写不敏感地复用已有 `source/Source` 目录，不移动或删除原文件。`SKILL.md`、`安装说明.md`、README、两份 SOP 同步。触发：用户明确其他使用者应按此逻辑在原文件路径下建工作区。
- **v1.0.6** (2026-12-24) — 统计报告改为 HTML 格式：新增 `scripts/stat_html.py` 渲染组件（正规 HTML `<table>` 表格、看板卡片、CSS 条形图、内联 SVG 饼图，自包含无外部依赖）；`trans_statics.py` 与 `stat_aggregate.py` 均输出 `.html`（不再输出 `|` 分隔的 md 表格），统计 JSON 结构不变。触发：用户反馈 md 表格用 `|` 间隔看不清楚，要求改成 HTML 表格。
- **v1.0.5** (2026-12-24) — 统计维度扩展为四类互斥口径并补齐跨使用者汇总路径：`scripts/trans_statics.py` 新增「文档内重复字数」「同批次跨文档重复字数」，判定优先级 `TM 匹配 > 文档内重复 > 跨文档重复 > AI 翻译（净）`，四类合计等于总字数，并保留「TM vs 非 TM」两分法对照；每次同时输出 `*_统计.json`（`document-translation.stats/v1`，含 `--submitter` / `--batch-id`）；新增 `scripts/stat_aggregate.py` 供 TM 维护人合并多份统计 JSON 出汇总报告；新增 `references/stats-reporting.md` 说明数据边界、人工汇总流程与服务端统计接入契约（不含内网地址、不自动外发数据）。触发：用户要求补充文档内重复与同批次跨文档重复统计，并探索服务端统计或人工汇总。
- **v1.0.4** (2026-12-24) — 修正工作区目录约定：原文件放 `Source/`、译文放同级 `Target/`、统计报告放同级 `TransStatics/`（三者并列，工作区根由使用者决定，技能不写死本机绝对路径）。`SKILL.md` 新增「工作区目录约定」节并统一译文/统计输出路径；`scripts/trans_statics.py` 新增 `--workspace-dir` 与 `--stat-dir`，`--source-dir` 指向 `Source` 时自动推导同级 `TransStatics`（保留旧用法兼容）；`安装说明.md`、仓库 `README.md` 同步。触发：用户明确统计报告路径不在原文件同路径，而在工作区 `TransStatics` 文件夹。
- **v1.0.3** (2026-12-24) — 新增图片展示形式的翻译统计功能：`references/prompt-and-wiring.md` 新增模板 D（pairs JSON 增加 `tm_match` 字段，由 Dify 侧标注该段是否 100% 命中知识库记忆库，实测可返回 true/false）；新增 `scripts/trans_statics.py`，按源文本字数（CJK 逐字计 1、英文单词/数字串计 1、空白与标点不计）统计总字数、AI 翻译字数、TM 匹配字数及占比，以 Markdown 看板摘要 + 统计表 + 文本条形图 + Mermaid 饼图形式输出到原文件同路径 `TransStatics/` 文件夹；多文档先总计、再按文档分别统计；`SKILL.md` 固化「步骤 4：统计报告」为默认流程，`安装说明.md` 同步更新。触发：用户要求新增如图片展示形式的统计功能并输出 md 统计报告。
- **v1.0.2** (2026-12-24) — 适配仓库转公开：`references/prompt-and-wiring.md` 移除内网 MCP endpoint，改为「地址由维护人单独提供，不入库」；`安装说明.md` 同步说明连接地址获取方式；版本号与 MANIFEST 同步。skill 翻译逻辑与 v1.0.1 完全一致。触发：仓库设为 public，包内不应出现内网域名与 endpoint。
- **v1.0.1** (2026-12-23) — 修 Windows 克隆后 `version_check.py` 误报 md5 不一致：仓库根新增 `.gitattributes`（`ai-translation/** text eol=lf`）保证跨平台 LF 检出；`version_check.py` 的 md5 改为对文本文件按 LF 归一化后计算，避免系统 `core.autocrlf=true` 把 LF 检出成 CRLF 导致校验失败。触发：Windows 克隆镜像后跑自检 FAIL。
- **v1.0.0** (2026-12-23) — 首次整合发布到 `doc-skills` 仓库 `ai-translation/document-translation/`，汇总本轮全部改动：
  1. **TM 统一走 Dify 知识库**：移除本地 TM 优先/双向匹配逻辑，删除 `tm_translate.py`、`tm_config.json`；技能只按核心驱动提示词调用 `mcp__dify-translation-mcp__技术文档AI翻译测试`，术语一致性由 Dify 服务端知识库保障。
  2. **调用 TM 不写死**：不指定、不列举、不绑定任何具体 TM 文件或知识库名称/数量；知识库当前只上传部分 TM、后续由专人陆续补充，技能自动跟随、无需改动。
  3. **输出格式与原文件相同**：`docx→docx`、`xlsx→xlsx`、`pptx→pptx`、`txt→txt`、`md→md`，纯译文以原文件为模板原位替换、保留结构与排版；双语对照沿用 `bilingual_export.py`。
  4. **新增 PDF → DOCX 逻辑（场景 C）**：`workbuddy-pdf` 提取文本 → MCP 翻译 → `python-docx` 组装 DOCX（纯译文/双语对照）。当前环境不支持生成 PDF，故 PDF 是「输出格式与原文件相同」的唯一例外，固定输出 DOCX、不降级为 txt/md。
  5. **版本控制**：新增 `VERSION`、`CHANGELOG.md`、`MANIFEST.json`（逐文件 md5）、`scripts/version_check.py`、`安装说明.md`，与同仓 `document-audit/dify-mcp-audit-report` 约定一致。
  6. **实跑验证**：xlsx（DHF 开发文档清单 → 纯译文 + 双语，中文残留 0）、docx + PDF（G99 三句 → 两份纯译文 DOCX，两次独立调用译文完全一致，中文残留 0）、DITA/XLIFF/imeCMS zip 包（25 成员、42 个 XLIFF target 全回填）。
  7. **通用化**：包内不含任何本机路径与私有配置，同事克隆仓库拷目录即可用；Dify 服务端提示词与知识库由作者统一维护。
  触发：需要把整套翻译 skill 纳入 GitHub 版本管理，供同事直接安装使用。
