# 反馈记录格式

追加到 `<工作区>/误报案例库.md`（skill 目录外，发包不覆盖），一条一块。用户反馈当场记，不要攒。由 `feedback.py --workspace <工作区> add` 自动追加。

```
## YYYY-MM-DD
- [场景] 触发情境（哪类文档/哪步）
- [现象] 哪里处理得不好、用户需要额外解释什么、漏了什么
- [裁定] 用户给的正确口径（原话或准确转述）
- [回灌] 改到哪个文件 / 待回灌
- [状态] 待处理 / 已处理(版本 vX.Y, 日期)
```

## 回灌触发
- 同类反馈累计 **2 次** → 必须回灌，不等用户再说。
- 用户明说"优化/更新这个 skill" → 立即回灌全部待处理项。
- 模板/提示词更新 → 同步 `references/report_structure.md` 并升版本。

## 回灌去向
| 反馈类型 | 落到哪 |
|---|---|
| 结构/流程错 | SKILL.md 正文 |
| 模板变了 | references/report_structure.md |
| 新误报类型 | references/false_positive_baseline.md |
| 脚本坑/新参数 | scripts/ 或 SKILL.md 常见坑 |
| 配置差异 | 只改使用者自己的 config.md，不动正文 |
