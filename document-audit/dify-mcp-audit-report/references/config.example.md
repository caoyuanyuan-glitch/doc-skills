# 配置说明（正常不用手填）

别人复用时拷完目录，在项目根目录跑一条即可自动生成 config.md：
```
python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/setup.py
```
工作区不被自动识别时加 `--workspace <路径>`，工具名不同加 `--tool <名称>`。
只有 setup 报缺项且无法自动识别时，才按下例手改 config.md（不改 SKILL.md 正文）。

```markdown
# dify-mcp-audit-report 配置

- MCP 工具名：文档审核测试
- MCP endpoint：从 ~/.workbuddy/mcp.json 的 mcpServers.<name>.url 读取；若无直连，用 DeferExecuteTool 逐次调用（慢）
- 审核工作区：<你的工作区根目录，如 C:\MyAuditWorkspace>
  - 模板/规范目录：<工作区>/审核依据
  - 临时目录：<工作区>/.tmp
  - 报告目录：<工作区>/审核报告
- Python（含 PyMuPDF）：<解释器绝对路径>
- 统计校验脚本：<工作区>/审核依据/<audit_report_stats.py>

## 本机备注（可选）
- 模板命名习惯：report_template_YYYYMMDD.md / 审核报告模板_结构化_YYYYMMDD.md
- 误报规则库：<工作区>/误报过滤规则库_v*.md，按 mtime 取新
```
