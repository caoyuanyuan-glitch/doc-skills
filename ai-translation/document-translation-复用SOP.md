# document-translation 技能包使用说明

一个用于中英文档翻译的 WorkBuddy 技能包，支持普通文档和 DITA/XLIFF 结构化包。术语与翻译记忆库由 Dify 知识库统一维护，使用者无需配置本地词库。
交付物：`document-translation-通用版.zip`

---

## 一、安装什么

| 依赖 | 说明 |
|---|---|
| WorkBuddy | 已安装并能正常进入对话 |
| Python 3.8+ | 需在 PATH 中（`python --version` 可查） |
| python-docx、openpyxl | 翻译 docx/xlsx 时需要，执行 `python -m pip install python-docx openpyxl` |
| dify-translation-mcp 连接器 | 在 WorkBuddy 左下角「+」→ 连接器里启用 |

---

## 二、怎么安装

1. 解压 `document-translation-通用版.zip`，得到 `document-translation` 文件夹。
2. 把它放到用户级技能目录：`~/.workbuddy/skills/document-translation/`
   - `~` 指你的用户主目录（Windows / macOS / Linux 通用）。
   - 目录名必须是 `document-translation`，`SKILL.md` 直接位于该目录下（不要多套一层）。
3. 重启 WorkBuddy。
4. 左下角「+」→ 技能，确认列表里出现 `document-translation`。

---

## 三、怎么使用

在 WorkBuddy 对话里说明用 `document-translation` 技能，并给出要翻译的内容和目标语言，例如：

- 翻译一段文本：
  > 用 document-translation 技能把这段文本翻译为英文：……

- 翻译一个文档（docx / xlsx / pptx / txt / md）：
  > 用 document-translation 技能把这个文件翻译为英文，并做成中英双语对照：……

- 翻译 DITA / XLIFF / imeCMS 包（zip）：
  > 用 document-translation 技能把这个 zip 包翻译为英文，返回译文包：……

技能会自动完成翻译并给出结果（纯译文、双语文件或译文 zip 包）。

术语与翻译记忆库由 Dify 知识库统一维护，技能不写死要调用哪个 TM，会自动使用知识库里当前已上传的全部 TM（后续新增的也会自动用上）。如需调整术语或译法，联系知识库维护人更新即可，无需改动本技能包。
