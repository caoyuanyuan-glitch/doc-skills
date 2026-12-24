---
name: plm-controlled-doc-flow
display_name: PLM 受控流程
display_name_en: PLM Controlled Doc Flow
description: Execute or guide the "无实物说明书受控流程" (non-physical manual controlled-document release flow) on MGI's PLM R&D platform (rd.mgi-tech.com). This skill should be used when the user mentions 发起/跑受控流程、无实物说明书受控、说明书升版、创建受控流程、PLM 文档修订流程, or asks to control/release a manual document in the PLM system. It contains the full SOP (two entry paths, approval-assignee rules, attachment upload, 6 pre-run confirmations), the known pitfalls, and a bundled local browser-automation toolkit. Critical: never click the final 同意/提交审批/最终提交 — the user always does that manually.
agent_created: true
---

# PLM 无实物说明书受控流程

## Overview

发起"无实物说明书受控流程"的完整能力：规则、判定、易错点、审批人指派、附件上传，以及一套本地浏览器自动化工具包。流程平台是智造 PLM 研发新平台 `https://rd.mgi-tech.com`。

## When to Use

- 用户说"发起/跑受控流程""无实物说明书受控""给某文档升版并创建流程""PLM 文档修订流程"。
- 用户提供文档编号（如 `H-020-001053-00`）并要求走受控发布。
- 用户问审批人怎么填、模板选哪个、文件传哪里、为什么状态 Create 不算完成等。

## Non-negotiable safety boundary

**自动化到此为止，绝不越界：**
- 可以自动：升版、创建流程、选模板、填流程名称、关联 CR/CO、填审批人、上传附件、填审批意见。
- **绝不可以**：点击「同意」「提交审批」「最终提交」。审批意见确认无误后，必须停下来让用户本人手动点「同意」，流程才进入「审核」状态。
- 完成判据：流程状态推进到「审核」才算真正发起；状态 `Create` 只是创建，尚未提交。
- 遇到按钮/弹窗定位失败，明确报「异常中止」并停止，不能静默继续造成假完成。

## Step 1 — Mandatory pre-run confirmations (ask before any action)

Never start until the user has confirmed all six:

1. 文档是否**自动关联 ECR**？未关联 → 路径 A（从「我的 DMR」发起）；已关联 → 路径 B（从 ECR 发起，步骤不同）。
2. **实物还是无实物**？实物 → 另一平台（本技能不覆盖，需另学）；无实物 → 本平台 `rd.mgi-tech.com`。
3. 文档编号是**一个还是多个**？多个 → 逐个升版、逐个添加文档、逐个传附件。
4. 是否需要填**货号**？需要时在处理文档详情「编辑 DMR」里填。
5. 是否需要填**软件版本号**？同上。
6. 本次要上传文件的**本地目录路径**？不要沿用上次的路径；文件按文档编号命名放在该目录，相同编号的一批全部上传。

## Step 2 — Load the full SOP

Read `references/SOP_无实物说明书受控流程.md` in full before executing. It contains:
- 前置判断（只有状态=发布的文档可升版；审核状态不行）
- 路径 A 九步操作、路径 B（从 ECR 发起）八步操作
- 评审流程模板映射（仪器设备→YQ、软件→SJ）
- 流程命名格式 `<说明书受控申请>产品型号+语种+说明书`
- CR/CO 必填规则（看变更实质，不看编号前缀；弹窗只列进行中单据）
- 审批人指派规则（指派 vs 增加、节点描述必填、文控人数按使用工厂）
- 附件上传正确位置（文档本体「编辑 DMR」→「上传附件」，不是流程审批意见区）
- 一页速查、易错点清单、实测记录

## Step 3 — Execution

Two modes, choose per the user's environment:

**Mode 1 — Browser automation toolkit (bundled):** `assets/PLM-Flow-Assistant-local.zip` is a self-contained local toolkit: a Chrome CDP bridge + a local web console. Extract it to a working directory. Setup: Node.js 22+, Chrome, company intranet/VPN, user logs in with their own PLM account. Run `start-all.cmd` (starts Chrome with debug port + the bridge), then open the console at `http://127.0.0.1:18765/`. The console generates a CDP script from the flow draft (document numbers, template, flow name, CR/CO, etc. entered once up front) and executes it, with a live progress/status display. Security boundary is built in: the bridge whitelists commands and blocks 同意/提交审批/最终提交. Read the toolkit's `使用说明.txt` / `INSTRUCTIONS.txt` after extracting.

**Mode 2 — Guided manual execution:** walk the user through the SOP step by step, verifying each state transition. Use this when automation isn't available or the user prefers to click themselves.

In either mode, honor the safety boundary in the section above.

## Reference data accumulated from past runs

- 演示文档 `H-020-001053-00`（DNSEQ-T1+ Genetic Sequencer User Manual_English_IVDR_SZ），升 8.0，流程 `WF01-T-0032912`。
- 另一文档 `H-020-001077-00`，升 7.0，流程 `WF01-T-0032924`。
- 审批人基线（13 人，照搬上一版本审批历史）：编制=雷婉艺(leiwanyi)、深圳文控=马春怡(machunyi)、智造文控=谢梦(xiemeng)、系统工程师=韦小芳(weixiaofang)、产品经理=许海芬(xuhaifen)、研发工程师=邵丽娟(shaolijuan)+林羽珊(linyushan1)、DQA=熊妍(xiongyan)、FAS工程师=方建(fangjian1)、知识产权工程师=李萌(limeng2)、资质工程师=李学刚(lixuegang)、FSE工程师=崔素芬(cuisufen)、仪器项目经理=马倩倩(maqianqian)。审批节点顺序可与上一版不同，只要人员齐全。
- 文控人数 = 文档「使用工厂」个数：武汉→谢梦（智造文控）、深圳→马春怡（深圳文控）、青岛→刘亚男（青岛文控）。
- 本地素材目录（历史）：`E:\33-Dolphin\20-ECR2.0\release` —— 但每次跑前都要重新向用户确认，不要沿用。

## Scope limits

- 本技能只覆盖**无实物说明书**受控流程。**实物说明书**在另一个平台，尚未学习——遇到时明确告知用户本技能不覆盖，不要猜测步骤。
- CR/CO 路径 B（从 ECR 发起）时，CR/CO 由系统自动绑定，不要手动去「选择」。

## Registering this skill

This skill is listed in `~/.workbuddy/skills/skill-library/scripts/registry.json` so it appears in the visual skill panel.
