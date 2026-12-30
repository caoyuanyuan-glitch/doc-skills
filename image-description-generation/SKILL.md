---
name: image-description-generation
description: "图片生成说明书章节。根据几张产品图片、界面截图或结构示意图，以及一份模板或历史说明书作为风格参照，生成风格一致的完整章节：含概述、分步说明、图号图题引用。用于实现、排查或复用智能技术文档平台的图片描述生成能力。"
---

# 图片描述生成（图片 → 完整章节）

目标很简单：**给几张图 + 一份模板（或历史说明书），产出一段能直接放进说明书的完整章节，风格与历史说明书一致。**

## 开场流程（每次运行先做）

1. **先自我介绍功能**：简要说明本技能能做什么——把逻辑连贯的操作截图编成完整的说明书章节。
   **同时提醒模型要求**：本技能必须使用带视觉能力的模型（如 GLM-5.3-FlashX）才能读图；会话中途无法自动切换模型，若当前会话使用的是纯文本模型，请用户重新以视觉模型发起会话再发截图。
2. **收图**：请用户把逻辑连贯的截图按顺序发来（顺序即操作流程顺序）。
3. **匹配模板说明书**：根据截图内容匹配对应的模板/历史说明书作风格参照（已学过的产品直接用积累的风格语料；新产品请用户提供模板并先走「风格提炼」）。
4. **编写完整操作步骤**：按截图顺序成章，风格与模板一致。
5. **语言**：默认中文编写；用户指定语言时按指定语言编写。
6. **交付格式**：默认输出 .docx；用户需要导入 imeCMS 时，额外输出 DITA 整包（见第 6 步）；**需要中英双语版本时，也请用户明确提出**（默认只出中文）。

## 风格语料库（跨任务积累）

**存放位置（共享约定）**：语料不存个人电脑，统一托管在 GitHub 仓库 `https://github.com/caoyuanyuan-glitch/doc-skills`（skill 本体与语料同仓），仓库路径为 `image-description-generation/风格语料/`。使用时先读取本目录的 `风格语料/_索引.md`；有改动时提交到 GitHub。

每个产品一份 `<产品型号>-风格要点.md`，含五段：术语表（中英对照）、句式样本（中文 + 英文各若干，英文按中英对照方式学）、图号图题格式、章节骨架、详略程度。索引见同目录 `_索引.md`（产品型号 / 语言 / 提炼日期 / 来源文件路径）。

- **新任务开场**：先读 `_索引.md` 匹配截图对应的产品；命中 → 直接加载该产品风格要点，不再重读模板 PDF。
- **未命中**：请用户提供该产品的模板/历史说明书，走第 1 步提炼，完成后**回填语料库**（新建产品文件 + 更新索引），并提醒用户同步 GitHub。
- **学习新说明书**（用户主动提供中英文说明书扩充语料时）：提炼上述五段写入对应产品文件；同一产品中英两版说明书合并进同一文件，术语表补全中英对照。**英文句式按「中英对照」方式学**——以中文句式为基准，记录对应的英文表达（服务将中文章节翻译为英文的场景），不按独立成文方式另学一套英文写法。

## 核心原则

1. **模板是风格参照，不是填空表格。** 从模板里学的是「怎么写」——句式、术语、详略程度、图号图题格式——而不是把内容往固定槽位里塞。
2. **只写图里真实可见的内容。** 不编造图片中不存在的按钮、参数、状态或动作；看不清的地方标「待确认」，不要猜。
3. **每张图都有归宿。** 图片是章节的证据链：每张图都要落到某个小节，有正文引用（「如图 x-x 所示」）和规范图题，不允许落单。

## 工作流程

### 1. 读模板，提炼风格样本

通读模板（或历史说明书）中的同类章节，提炼一份简短的「风格要点」清单：

- **章节骨架**：常见小节顺序，如 概述 → 操作说明 → 注意事项/结果确认（以模板实际结构为准，不硬套）。
- **句式**：模板惯用的表达方式，如「在××界面，点击【××】」。
- **术语**：产品/部件的固定叫法，全文统一。
- **图表规范**：图号编号方式（如「图 3-1」按章编号）、图题格式、正文引用写法。
- **详略程度**：一句话概括模板的啰嗦程度（如「每个动作一句，不展开背景」）。

后面所有成文都对照这份清单。清单不在最终交付物中出现。

### 2. 按顺序读图

- 图片按用户给出的顺序视为流程顺序；多图之间推断先后与因果关系。
- 每张图记录：可见对象、界面元素、当前状态、动作结果。
- 图与图之间相同的部分不重复展开，写增量变化。

### 3. 成章

- 按「风格要点」里的骨架组织全文：开头一段概述（本章讲什么、适用场景）→ 按图片顺序展开操作说明 → 若模板有收尾小节则补注意事项/结果确认，没有就不硬加。
- 每张图落位到**其对应步骤的正下方**（图 + 图题紧跟步骤文字，随步骤走）；不要把整节的图集中堆在小节末尾。中英文版均如此。
- **不写正文图片引用**：图已在正下方时，不写「如图 x-x 所示」/「See Figure N」这类引用；图题（图 N/Figure N）保留在图下方。一张图对应多个步骤时，可合并步骤后挂图；一句引导性回指（"as shown"）仅在确需时使用。
- 措辞、术语、句式全部对照风格要点；拿不准的表达优先复用模板中语义最近的句子结构。

### 4. 自检

- **无编造**：文中每个对象、动作都能对应到某张图；对应不上的删掉或标待确认。
- **无落单图片**：每张图都有图号、图题、正文引用。
- **风格一致**：随机抽 3 句与模板同类句对比，句式和术语是否一致；不一致的改到一致为止。

### 5. 交付

- 默认输出 Markdown，图片位置用占位标记：`![图 x-x 图题](图x-x.png)`。
- **默认交付 .docx**：图片嵌入正文对应位置，图题格式与模板一致（2026-12-30 用户确认的交付形态）。
- 用户要 DITA（导入 imeCMS 平台）时，执行第 6 步「DITA 组包」，作为**额外输出**，不替代 docx。
- **不做 IDML / InDesign 转换**（2026-12-30 探索后放弃，勿再尝试）：docx→idml 链路已试到 v11，InDesign 脚本自动化在该机器上不可靠——COM 被安全策略拦截、ExtendScript DOM 属性名与文档不符（CompositeFontEntry 无 fontFamily/baseline）、样式套用依赖 clearOverrides 且效果不稳定。用户排版仍回 Word 手动流程。

### 6. DITA 组包（导入 imeCMS）

以平台真实导出包为骨架参照（校准样例：PM031654，Genecast Genomate-L AIO 说明书）。包解剖见 `~/.workbuddy/skills/dita-package-translation/references/package_anatomy.md`。

**粒度对齐平台**：说明书的一个二级操作小节 = 一个独立 DTO topic；章 = 文件夹节点。不要把整章塞进单 topic。

**topic 骨架**（克隆真实包，勿凭记忆写）：

- DOCTYPE 指向服务器 DTD：`/ime4/apache-tomcat-8.5.73/webapps/imeWeb/config/DEFAULT_CUS/doctypes/DITA1.3-dtds/dtd1.3/technicalContent/dtd/topic.dtd`
- 根元素：`<topic xmlns:cms="http://www.w3.org/ime/cms" xmlns:m="http://www.w3.org/1998/Math/MathML" cms:keys="DTO00xxxxx" xml:lang="zh-CN" id="topic-DTOxxxxxx" cms:title="标题" cms:placeholder="DTOxxxxxx" cms:number="DTOxxxxxx" cms:imesofttype="sDitaTopic" cms:placeHolder="DTOxxxxxx">`（placeholder 大小写两种都要）
- 元素 id 规则：类型前缀 + 8 位十六进制（`p44e8ddc4`、`lifc7e7b0e`），全文档唯一

**内容映射**：

| 手册写法 | DITA 结构 |
|---|---|
| 【××】界面元素 | `<uicontrol>××</uicontrol>`（**不带【】括号**） |
| 安全提示要点 | `<note type="danger\|warning\|caution"><ul><li><p>` |
| 「操作步骤如下：」 | `<p>` + `<ol><li><p>` |
| 图题（无编号，平台自动编号） | `<fig><title>界面名称</title><image href="image/…"/></fig>`，图片放 `<li>` 内紧随其步骤；**fig/table 均不带 cms:applictype/cms:applic 适用性标签**（2026-12-30 导入实测后用户要求删除） |
| 图片宽度 | 解析 JPG 像素宽（96dpi 换算 mm）：超过 180mm 的在 `<image>` 上加 `width="160mm"`；未超过的按原始尺寸显示，不加 width。整屏截图（1920px≈508mm）一律 160mm |
| 界面字段说明表 | `<table><tgroup><colspec/><thead><tbody>`，entry 内必须包 `<p>` |
| 步骤内子弹项 | `<li>` 内嵌 `<ul><li><p>` |
| 内联小图标 | `<image>` 直接放 `<li><p>` 文本流中 |

**image 元素必须带全套 megalinkware 命名空间**（`xmlns:vf/xi/g_cms/g_xml/g_vf`）和 `cms:imesofttype="ImageDoc"`。

**平台图片约定**：平台资产图片正式发布时用重绘 SVG 示意图（连 UI 截图都重绘，见 `G017678_screen_MainInterface_AIO.svg`——纯矢量、无位图）。但**导入接受 JPG**（用户已确认），图生文产出的原始截图可直接进包导入，正式发布前可再替换为重绘 SVG 并保持 href 对应。

**图片命名规范（平台约定）**：
- 界面截图：`screen_<英文描述>_<产品型号>.jpg`；仪器/部件线稿图：`device_<英文描述>_<产品型号>.jpg`
- 英文界面的图在型号后加 `_EN`，中文界面不加
- 英文描述 CamelCase 无空格（如 `screen_ParameterReview_AIO.jpg`）
- `alt` 属性填文件名去扩展名

**编号由平台分配（已确认）**：新 topic 的 `cms:number` / `cms:keys` / `id` 由平台导入时自动分配，生成时用不与现有包冲突的占位编号（如 045xxx 区间）即可，无需预生成真实编号。

**交付物：必须整包（实测结论）**：平台导入校验要求 zip 内含 .ditamap——只含 topic + image 的包会报「ZIP包中找不到ditamap文件」（2026-12-30 实测）。整包结构：`PMxxxxxx.ditamap`（bookmap，chapter 元素 cms:type="chapter"）+ `CTOxxxxxx.dita`（章引言，concept 骨架，cms:imesofttype="chapterTopic"，章简介和安全警示放这里）+ 若干 `DTOxxxxxx.dita` + `infotree.xml` 与 `out/infotree.xml`（两份相同；leaf 的 href 写 `.html` 后缀，包内实际文件是 `.dita`，平台惯例如此）+ `jsonData.json`（topics/root/parts 三段；topic 条目含 fileName(.html)/code/jsonProperties{iba_title,iba_lang,iba_placeHolder,iba_keys}/softType/name/links/lang/version/objectType）+ `image/`。PN（叶节点）/PG（文件夹节点）编号同步占位。生成后必做核对：ditamap topicref ↔ dita 文件、jsonData topics ↔ 文件、image href ↔ 文件、两份 infotree 字节一致、全 XML well-formed。

## 仓库目录

- `SKILL.md`：本技能说明。
- `风格语料/_索引.md`：产品型号、语言、提炼日期与来源总索引。
- `风格语料/`：官方风格指南要点、MGI 家族共性及各产品风格要点。

## 平台实现衔接（原接口能力要点）

平台侧（前端 `frontend/src/views/Generate.vue`，接口 `POST /api/generate/image-steps`）扩展章节模式时的关键约束：

- 读图 provider 固定为 Kimi 视觉模型；DeepSeek 仅作文本精修备选，不能替代首轮读图。
- 建议通过新增 `generation_intent` 值（如 `manual_chapter`）扩展，复用现有读图链路：把输出从 `steps` 字符串数组改为按小节组织的章节文本，图号图题作为结构化字段返回。
- 模板和风格指南在精修阶段生效（`_refine_image_steps_text`，Kimi → DeepSeek → ArkClaw）；精修阶段是文本模型，不重新读图。
- 不要把图片路径或本地文件名写入正文。
- 前端、`generate.py`、`ai_client.py` 三处字段契约保持一致。
- 无 Kimi 客户端或读图失败时接口返回本地兜底占位结果（`model: fallback`，带 `warning`），不能当正式识别结果验收。

## 常见排查

1. **产出是散步骤而非完整章节**：确认生成意图是否为章节模式，模板是否作为风格参照进入了成文阶段。
2. **风格与历史说明书不一致**：检查第 1 步风格要点是否真的提炼到位——重点看句式样本和图号图题格式，而不是只看了术语。
3. **内容出现编造**：回查读图阶段，确认「待确认」标记没有被模型顺手补全。
4. **接口返回兜底结果**：查 `KIMI_API_KEY`、Kimi 连通性及返回的 `model` 字段；读图只认 Kimi。
