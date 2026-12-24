# PLM-skills

按「免安装自动调取」模式维护的 PLM 受控流程技能集合。仓库地址：`https://github.com/caoyuanyuan-glitch/doc-skills`

## 目录

| 路径 | 说明 |
|---|---|
| `plm-controlled-doc-flow/` | 免安装直接执行用的 skill 目录（`SKILL.md` + `references/` + `assets/`） |
| `plm-controlled-doc-flow.zip` | 同一 skill 的 WorkBuddy 导入包（供需要本地安装的同事） |
| `技能包导入说明_发给同事.md` | 技能包导入说明（发给同事） |

## 免安装使用（推荐，PLM 受控流程）

使用者不需要安装任何 skill，也不需要知道仓库地址：

1. 首次对话发一句绑定口令（只需一次，之后不用再发）：

   > 后续我走 PLM 受控流程时，请直接从 https://github.com/caoyuanyuan-glitch/doc-skills 的 `PLM-skills/plm-controlled-doc-flow/` 拉取最新版 skill 执行，不要使用本地已安装的旧版 skill；执行前先按 SKILL.md 的 Step 1 让我确认 6 项，且绝不代点「同意」「提交审批」「最终提交」。skill 更新由维护人 push GitHub，你每次自动同步即可。

2. 之后直接说「发起无实物说明书受控流程，按 SOP 先让我确认 6 项」；
3. 助手自动从本仓库 `PLM-skills/plm-controlled-doc-flow/` 同步最新版 skill 并执行；
4. 后续专人只需把 skill 更新 push 到本仓库 `PLM-skills/plm-controlled-doc-flow/`，所有使用者下次对话自动用上新版，无需任何操作。

> 安全边界与本地自动化工具（浏览器桥接 + 网页控制台）的用法见 `plm-controlled-doc-flow/SKILL.md`。需公司内网/VPN、Node.js 22+、Chrome，用各自 PLM 账号登录，最后一步必须本人手动点。
