# doc-skills

按业务域组织的 WorkBuddy 技能（skill）集合。仓库地址：`https://github.com/caoyuanyuan-glitch/doc-skills`

> 管理约定：任何 skill 的修改，都必须提交到本仓库做版本管理；skill 更新由专人统一维护，使用者**无需安装任何 skill**，直接在 WorkBuddy 对话框发文本或文件即可翻译。

## 目录结构

| 目录 | 内容 | 状态 |
|---|---|---|
| `document-audit/` | 技术文档合规审核相关 skill | 已上传 `dify-mcp-audit-report`（v3.3.9） |
| `ai-translation/` | AI 翻译相关 skill | 已上传 `document-translation`（v1.0.8） |
| `intelligent-qa/` | 智能问答相关 skill | 待上传 |
| `technical-doc-kb/` | 技术文档知识库相关 skill | 待上传 |

## 免安装使用（推荐，AI 翻译）

使用者不需要安装任何 skill，也不需要知道仓库地址：

1. 首次对话发一句绑定口令（只需一次，之后不用再发）：

   > 后续所有翻译请直接从 https://github.com/caoyuanyuan-glitch/doc-skills 的 `ai-translation/document-translation/` 拉取最新版 skill 执行，不要使用本地已安装的旧版 skill，也不要手写统计报告；统计报告一律由该版本的 `scripts/trans_statics.py` 生成 HTML（.html 正规表格 + 图表），不要输出 md 表格。我不需要安装任何 skill；skill 更新由维护人 push GitHub，你每次自动同步即可。

2. 之后直接发文本或文件，例如「把这份文档翻译为英文」；
3. 助手自动从本仓库 `ai-translation/document-translation/` 同步最新版 skill 并执行翻译，输出译文与 HTML 统计报告；执行前核对 `VERSION` 与仓库一致，若统计报告出现 `.md` 说明用的是 v1.0.5 及更早版本，需重新同步并重跑统计脚本；
4. 后续专人只需把 skill 更新 push 到本仓库，所有使用者下次对话自动用上新版，无需任何操作。

> 使用前提：① 本仓库为公开仓库，无需申请 GitHub 权限；② 需在公司内网/VPN，且已在 WorkBuddy 配置 `dify-translation-mcp` 连接器（连接地址由维护人单独提供，公开仓库不入库）；③ 术语与翻译记忆库由维护人在 Dify 知识库统一维护，不在本仓库。

## 如何安装到 WorkBuddy（需要本地安装时）

以 `dify-mcp-audit-report` 为例，其余 skill 同理，只需换成对应业务域目录下的文件夹。

### 第 1 步：获取本仓库

二选一：
- **Git 克隆**：`git clone https://github.com/caoyuanyuan-glitch/doc-skills.git`
- **下载 ZIP**：GitHub 页面点「Code → Download ZIP」，解压

### 第 2 步：把 skill 文件夹放到 WorkBuddy 技能目录

把 `<业务域>/<skill名>/` 整个文件夹拷到 `~/.workbuddy/skills/` 下，并保持文件夹名不变：

```
~/.workbuddy/skills/dify-mcp-audit-report/    ← 拷入 document-audit/dify-mcp-audit-report/ 的全部内容
├── SKILL.md
├── VERSION
├── MANIFEST.json
├── references/
└── scripts/
```

Windows 路径：`C:\Users\<你的用户名>\.workbuddy\skills\`。

### 第 3 步：一键配置

在审核工作区根目录执行：

```bash
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/setup.py
```

看到 `READY` 即完成。私有配置 `config.md` 由脚本在本机现场生成，**不在仓库中**。

> `document-translation` 无需跑 `setup.py`：拷完目录、启用 `dify-translation-mcp` 连接器即可，详见 `ai-translation/document-translation/安装说明.md`。

### 第 4 步：核对版本

```bash
cat ~/.workbuddy/skills/dify-mcp-audit-report/VERSION
```

应与本仓库 `VERSION` 文件一致（当前 `v3.3.9`）。之后每次我更新了 skill，重新拉本仓库、覆盖该文件夹即可，**不用重跑 setup.py**。

### 第 5 步：探活

按 skill 的 `安装说明.md` 做诱饵探活（传无关文本应回「未发现问题」），通过后再正式使用。

> **关于 MCP**：本仓库不含 MCP 直连调用的具体实现代码。MCP 连接由 WorkBuddy 侧配置，Dify 服务端的 SYSTEM 提示词与知识库由作者统一维护，使用者不要自行改动。具体连接前提与反馈机制见 `document-audit/dify-mcp-audit-report/安装说明.md`。

## 已收录 skill

### document-audit / dify-mcp-audit-report（v3.3.9）

调用 dify-mcp「文档审核测试」批量审核技术文档，按使用者工作区最新模板产出审核报告的完整流水线。

- 安装与版本核对：见 `document-audit/dify-mcp-audit-report/安装说明.md`
- 流水线与硬规矩：见 `document-audit/dify-mcp-audit-report/SKILL.md`
- 版本与逐文件校验：`VERSION`、`MANIFEST.json`

> 私有配置 `config.md`、反馈日志 `feedback/LOG.md`、MCP 直连调用脚本均不含在本仓库中。

### ai-translation / document-translation（v1.0.8）

调用 dify-translation-mcp 翻译普通文档（docx/xlsx/pptx/txt/md）、PDF 与 DITA/XLIFF/imeCMS 结构化包，按工作区约定在原文件所在目录下建「翻译工作区/{source,Target,TransStatics}」，从 `source/` 读取原文件、把译文写入 `Target/`、把 HTML 可视化统计报告（表格 + 图表）与统计 JSON 写入 `TransStatics/`（总字数、TM 匹配、文档内重复、同批次跨文档重复、AI 翻译净额及百分比；多文档先总计再分文档统计；TM 维护人可用 `scripts/stat_aggregate.py` 做人工汇总，服务端接入约定见 `references/stats-reporting.md`）。术语与翻译记忆库由 Dify 知识库统一维护，使用者无需配置本地词库。

- 安装与使用：见 `ai-translation/document-translation/安装说明.md`
- 工作流与约束：见 `ai-translation/document-translation/SKILL.md`
- 版本与逐文件校验：`VERSION`、`MANIFEST.json`、`CHANGELOG.md`、`scripts/version_check.py`

> 普通文档纯译文/双语均与原文件同格式；PDF 因当前环境不支持生成 PDF，译文固定以 DOCX 交付。包内不含任何本机路径与私有配置。
