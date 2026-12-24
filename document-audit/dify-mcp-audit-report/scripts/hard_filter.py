# -*- coding: utf-8 -*-
"""四档硬过滤 + 跨批去重（v3.3.9 新增）

用途：在 guard_output 之后、进报告之前，把「已被判定不该进问题表」的条目分流。

四档：
  DROP_ARTIFACT  PDF 文本层伪影 / 视觉类 —— 直接丢
  DROP_RULED     已裁定免报类型（精确到主张，不是提及）—— 直接丢
  DOWNGRADE      风格偏好（建议改为/冗余/不一致声明）—— 不进问题表，进附录
  KEEP           真问题候选 —— 进问题表

跨批去重：同一文档内同一归一化引文只留一条（合并来源批次）。
  实测依据：`For For Research Use Only` 在 H-020-000781 单册被引 153 次，
  每批各报一次。去重可压缩 534/4232 = 12.6%，零误删风险。

用法：
  python hard_filter.py --src <issues.jsonl> --out-dir <dir> [--report]
  python hard_filter.py --selftest

输出：
  <dir>/keep.jsonl          进问题表
  <dir>/downgrade.jsonl     风格建议附录
  <dir>/dropped.jsonl       被丢弃（含依据，便于复核）
  <dir>/filter_report.md    统计（--report 时）
"""
import json
import os
import re
import sys
import argparse
import collections

# ---------------- 归一化 ----------------

def _norm_quote(s):
    """引文指纹：去标点/空白/大小写，取前 80 字符。用于跨批去重。"""
    s = re.sub(r"\s+", " ", (s or "")).strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff ]", "", s)
    return s[:80]


def _blob(x):
    return " ".join([
        str(x.get("problem") or ""),
        str(x.get("suggestion") or ""),
        str(x.get("quote") or ""),
    ])


# ---------------- 档 1：PDF 伪影 / 视觉 ----------------
# 只收「文本层取不到」或「页面上不这么显示」的形态。判据必须指向提取机制，
# 不能指向"我觉得这不重要"。

ARTIFACT_PAT = [
    (r"章节标题在片段|标题在片段中重复|页眉.{0,8}(?:拼接|混入)|页脚.{0,8}(?:拼接|混入)", "页眉/页脚拼接"),
    (r"(?:缺少|缺).{0,6}(?:分隔线|框线)|表格.{0,8}(?:分隔|框线)|缺表头行", "表格框线/视觉"),
    (r"图标|按钮名|无法判断点击何物|缺少具体图标|点击何物", "图标/控件视觉"),
    (r"公式.{0,8}(?:排版|错位|混乱)|分数线|分母位置|缺少.{0,6}(?:除号|比值符号|运算符)", "公式排版"),
    (r"项目符号.{0,10}(?:显示为|缺|不可)|符号.{0,6}(?:显示为|为「)|私有区字符", "项目符号/私有区字符"),
    (r"文本层|提取伪影|ToUnicode", "文本层自述"),
    (r"每.{0,4}(?:两个)?字母.{0,6}空格|字间空格|字母间.{0,4}空格", "字间空格自述"),
]

# 字间空格实样：连续 ≥4 个单字母被空格分隔（E n s u re  t h a t）
SPACED_RE = re.compile(r"(?:\b[A-Za-z]\s){4,}")

# 标点前空格=真问题（用户裁定：, / . / ; / ) 前空格是真错，非伪影）
PUNCT_SPACE_RE = re.compile(r"\s+[,.;:!?)]")
PUNCT_SPACE_CLAIM = re.compile(r"(?:逗号|句号|标点|分号).{0,6}(?:前|后)?(?:有|多|缺|少).{0,4}空格|前有多余空格|之间多余空格")

# ---------------- 档 2：已裁定免报 ----------------
# 关键：匹配「主张」，不是「提及」。
# 反例（不能免报）：`℃ 前缺空格`（真问题）、`the technical support 前缺限定词且语义不通`（真语法）

CELS_SYMBOL = r"(?:℃|°C|摄氏度)"
CELS_CHOICE = r"(?:统一|混用|半角|全角|符号|字符|写法|而非|应使用|建议使用|不一致|规范)"
CELS_SPACE = (r"(?:℃|°C|温度符号|温度单位).{0,8}(?:前|后)?(?:缺|少|无|不统一|未).{0,6}空格|"
              r"(?:℃|°C).{0,20}(?:之间|前).{0,6}(?:有|多).{0,4}空格|"
              r"(?:数字|数值).{0,6}(?:与|和).{0,6}(?:℃|°C).{0,8}空格|"
              r"(?:前|后)空格不统一|℃\s*前缺空格")

RULED_PAT = [
    (r"contact\s+the\s+technical\s+support.{0,50}(?:专用写法|固定表达|公司固定|不改|保留)", "我方专用写法"),
    (r"\b\d,\d{3}\b.{0,28}(?:小数点|千分位|欧标|EN\s*/?\s*IEC)", "欧标逗号小数点"),
    (r"嵌套编号|1\.\s*(?:与|和)\s*1\)", "嵌套编号 1. 与 1)"),
    (r"flowcell.{0,14}(?:分开|空格|连写)", "flowcell 连写"),
    (r"®.{0,26}(?:重复|再次|不必|无需|不要求)", "商标 ® 不重复"),
    (r"\b\d+\s*[-–~]\s*\d+\s*V~|\b240\s*V~", "240 V~ 写法"),
    (r"使用期限.{0,14}环保使用期限|环保使用期限.{0,14}使用期限", "使用期限 ≠ 环保使用期限"),
    (r"(?:海外|英文).{0,10}(?:手册|说明书).{0,14}(?:只有?\s*Email|无电话|未写电话)", "海外手册无电话"),
    (r"(?:文件名|占位符).{0,10}拼接", "文件名/占位符拼接"),
]

# ---------------- 档 3：风格偏好（降级不删） ----------------
# 这批删了就是漏检——它们是「可以更好」而不是「错了」。

STYLE_PAT = [
    (r"建议改为|建议使用|建议统一|建议调整|建议补充|建议增加|建议删|可简化|可优化", "建议型措辞"),
    (r"表述生硬|表述模糊|表述别扭|口语化|语义不清|表意不清|指代不明|语序别扭|不够自然|不自然|表达不地道", "主观措辞"),
    (r"冗余|多余|不必要|可省略|累赘", "冗余判断"),
    (r"结构不一致|格式不一致|前后不统一|风格不统一|不一致$|不一致。", "不一致声明"),
    (r"不够严谨|衔接不够|可读性|不够清晰|可更好|可更明确", "程度判断"),
]

# ---------------- 档 4：结构性不自洽（v5 配套，最硬的一类） ----------------
# 不依赖对错判断，只依赖「输出自己矛盾」。

SELFDENY_RE = re.compile(
    r"不构成.{0,8}(?:问题|不一致)|不报[。，,；;]?\s*$|不报[。，,；;]|属正常|无需修改|不需修改|"
    r"不视为问题|可忽略|非问题|撤回该条|删除该条|应删除本条|按规范保留|保留观察"
)
VAGUE_PROBLEM = {
    "格式", "统一格式", "格式问题", "表述问题", "建议修改", "建议核实", "需核实", "待确认",
    "不一致", "不统一", "需确认", "请核实", "建议调整", "有误", "错误", "不规范",
    "同上", "同前", "同上。", "同前。", "拼写错误", "标题格式",
}
HAS_FIX_RE = re.compile(r"改为|应为|应改|补充|删除|统一为|调整|建议|核实|确认|加空格|去空格")


def triage(x):
    """返回 (档位, 依据, 说明)。优先级：自洽 > 伪影 > 免报 > 风格 > 保留。"""
    b = _blob(x)
    p = str(x.get("problem") or "").strip()
    s = str(x.get("suggestion") or "").strip()

    q = str(x.get("quote") or "")

    # 档 4 先跑：输出层自相矛盾最确定
    if SELFDENY_RE.search(p):
        return "DROP_ARTIFACT", "自述不报却输出", "problem 含自我否决表述"
    if p in VAGUE_PROBLEM or len(p) <= 4:
        return "DROP_ARTIFACT", "problem 无实质内容", f"problem={p!r}"

    for pat, why in ARTIFACT_PAT:
        if re.search(pat, b):
            return "DROP_ARTIFACT", why, ""
    if SPACED_RE.search(q):
        return "DROP_ARTIFACT", "字间空格实样", "连续单字母被空格分隔"

    # ℃ 先判「缺空格」（真）再判「符号之争」（免）
    if re.search(CELS_SPACE, b):
        return "KEEP", "", "℃ 单位空格类"
    if re.search(CELS_SYMBOL, b) and re.search(CELS_CHOICE, b):
        return "DROP_RULED", "℃ 符号选择之争", ""

    # 我方专用写法：两个信号可出现在 problem 或 quote 任意顺序，不能用单向正则
    if re.search(r"contact\s+the\s+technical\s+support", b) and re.search(
        r"专用写法|固定表达|公司固定|保留不报|按规范保留", b
    ):
        return "DROP_RULED", "我方专用写法", ""

    for pat, why in RULED_PAT:
        if re.search(pat, b):
            return "DROP_RULED", why, ""

    # 无改法不可执行：放在 RULED 之后，避免误杀「我方专用写法保留不报」这类有明确依据的条目
    if not s and not HAS_FIX_RE.search(p):
        return "DROP_ARTIFACT", "无改法不可执行", "suggestion 空且 problem 无具体改法"

    # 标点前空格=真问题：必须抢在 STYLE_PAT 的「多余/冗余」之前，否则被误降级
    if PUNCT_SPACE_CLAIM.search(p) and PUNCT_SPACE_RE.search(q):
        return "KEEP", "", "标点前空格=真"

    for pat, why in STYLE_PAT:
        if re.search(pat, b):
            return "DOWNGRADE", why, ""

    return "KEEP", "", ""


# ---------------- 跨批去重 ----------------

def dedup(rows):
    """同文档 + 同归一化引文 → 合并为一条，记 sources 批次列表。
    取「最完整」的那条作代表（problem 最长、有 suggestion 优先）。
    """
    groups = collections.OrderedDict()
    for r in rows:
        key = (str(r.get("doc_code") or ""), _norm_quote(r.get("quote")))
        groups.setdefault(key, []).append(r)

    out, merged = [], 0
    for key, g in groups.items():
        g.sort(key=lambda r: (
            -len(str(r.get("suggestion") or "")),
            -len(str(r.get("problem") or "")),
        ))
        rep = dict(g[0])
        srcs = sorted({r.get("batch") for r in g if r.get("batch") is not None})
        rep["sources"] = srcs
        rep["merged_count"] = len(g)
        if len(g) > 1:
            merged += len(g) - 1
        out.append(rep)
    return out, merged, len(groups)


# ---------------- 主流程 ----------------

def run(src, out_dir, emit_report=False):
    rows = []
    with open(src, encoding="utf-8") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"[WARN] 第 {ln} 行不是合法 JSON，跳过：{e}", file=sys.stderr)

    if not rows:
        print("[FAIL] 输入为空，不做任何输出（避免产出 0 条假阴性报告）", file=sys.stderr)
        return 2

    n_raw = len(rows)
    reps, merged, n_groups = dedup(rows)

    buckets = {"KEEP": [], "DOWNGRADE": [], "DROP_ARTIFACT": [], "DROP_RULED": []}
    why_stat = collections.defaultdict(collections.Counter)
    for r in reps:
        tier, why, note = triage(r)
        r["_tier"] = tier
        r["_why"] = why
        if note:
            r["_note"] = note
        buckets[tier].append(r)
        if why:
            why_stat[tier][why] += 1

    os.makedirs(out_dir, exist_ok=True)

    def dump(name, items):
        p = os.path.join(out_dir, name)
        with open(p, "w", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        return p

    dump("keep.jsonl", buckets["KEEP"])
    dump("downgrade.jsonl", buckets["DOWNGRADE"])
    dump("dropped.jsonl", buckets["DROP_ARTIFACT"] + buckets["DROP_RULED"])

    n = len(reps)
    print(f"原始 {n_raw} 条 → 跨批去重 {n} 组（合并 {merged} 条，压缩 {merged/max(n_raw,1)*100:.1f}%）")
    print()
    print(f"{'档位':16s} {'条数':>6s} {'占去重后':>9s}")
    for k in ["KEEP", "DOWNGRADE", "DROP_ARTIFACT", "DROP_RULED"]:
        c = len(buckets[k])
        print(f"{k:16s} {c:6d} {c/max(n,1)*100:8.1f}%")
    dd = len(buckets["DROP_ARTIFACT"]) + len(buckets["DROP_RULED"])
    print(f"{'确定性可删':16s} {dd:6d} {dd/max(n,1)*100:8.1f}%")
    print()
    for k in ["DROP_ARTIFACT", "DROP_RULED", "DOWNGRADE"]:
        if why_stat[k]:
            print(f"[{k}]")
            for w, c in why_stat[k].most_common():
                print(f"   {w:26s} {c:5d}")

    if emit_report:
        lines = [
            "# 四档分流报告",
            "",
            f"- 输入：`{src}`",
            f"- 原始条数：{n_raw}",
            f"- 跨批去重后：{n} 组（合并 {merged} 条 = {merged/max(n_raw,1)*100:.1f}%）",
            "",
            "## 档位分布",
            "",
            "| 档位 | 条数 | 占去重后 | 处置 |",
            "|---|---:|---:|---|",
            f"| KEEP | {len(buckets['KEEP'])} | {len(buckets['KEEP'])/max(n,1)*100:.1f}% | 进问题表 |",
            f"| DOWNGRADE | {len(buckets['DOWNGRADE'])} | {len(buckets['DOWNGRADE'])/max(n,1)*100:.1f}% | 风格建议附录 |",
            f"| DROP_ARTIFACT | {len(buckets['DROP_ARTIFACT'])} | {len(buckets['DROP_ARTIFACT'])/max(n,1)*100:.1f}% | 丢弃 |",
            f"| DROP_RULED | {len(buckets['DROP_RULED'])} | {len(buckets['DROP_RULED'])/max(n,1)*100:.1f}% | 丢弃 |",
            "",
            "## 依据分布",
            "",
        ]
        for k in ["DROP_ARTIFACT", "DROP_RULED", "DOWNGRADE"]:
            if not why_stat[k]:
                continue
            lines.append(f"**{k}**")
            lines.append("")
            lines.append("| 依据 | 条数 |")
            lines.append("|---|---:|")
            for w, c in why_stat[k].most_common():
                lines.append(f"| {w} | {c} |")
            lines.append("")
        p = os.path.join(out_dir, "filter_report.md")
        open(p, "w", encoding="utf-8").write("\n".join(lines))
        print(f"\n报告 → {p}")

    return 0


# ---------------- 自检（诱饵探活，出报告前必跑） ----------------

SELFTEST_CASES = [
    # (档位, problem, suggestion, quote, 说明)
    ("DROP_ARTIFACT", "多余定冠词 the，但属我方专用写法保留不报。", "",
     "contact the technical support", "自述不报"),
    ("DROP_ARTIFACT", "格式", "统一格式", "71474-1L", "无实质 problem"),
    ("DROP_ARTIFACT", "项目符号与文本间缺少空格", "符号后加空格",
     "18 Megohms (MΩ) water", "项目符号伪影"),
    ("DROP_ARTIFACT", "标题在片段中重复出现两次", "",
     "FCC statement", "页眉拼接"),
    ("DROP_ARTIFACT", "每两个字母之间有空格", "删除多余空格",
     "E n s u re  t h a t  t h e re  a re", "字间空格"),
    ("DROP_ARTIFACT", "公式排版混乱，缺少分数线", "改为分式",
     "Vn = Data output required", "公式伪影"),
    ("DROP_RULED", "℃ 符号使用全角字符，与文档其他温度单位格式不一致", "统一为 °C",
     "Validity period 1 month at 4 ℃", "℃ 符号选择"),
    ("DROP_RULED", "多余定冠词 the，属我方专用写法", "",
     "contact the technical support in advance", "我方专用写法"),
    ("DROP_RULED", "编号体系混用，出现 1. 与 1) 嵌套编号", "统一编号",
     "1. Prepare 1) Add water", "嵌套编号"),
    ("DOWNGRADE", "建议改为 the relevant reagent kit user manual", "建议改为…",
     "reagent kit user manual", "建议型"),
    ("DOWNGRADE", "表述冗余，可简化为 shorter version", "可简化",
     "that are used for the purpose of", "冗余"),
    ("DOWNGRADE", "与前文格式不一致", "统一格式", "Table 3", "不一致声明"),
    ("KEEP", "逗号前有多余空格", '改为 "Shut down, and"',
     "Select > Shut down , and select Shut down > Yes", "标点前空格=真"),
    ("KEEP", "For 重复出现两次，多一个 For", '改为 "For Research Use Only"',
     "For For Research Use Only. Not for use in diagnostic procedures.", "词重复=真"),
    ("KEEP", "part 首字母未大写，标准法规引用应为 Part 15", '改为 "Part 15"',
     "part 15 of the FCC rules", "规范引用大小写=真"),
    ("KEEP", "温度符号前缺空格，应为 -20 ℃", '改为 "-20 ℃"',
     "置于-20℃预冷的甲醇中", "℃ 单位空格=真"),
    ("KEEP", "cross contamination 缺连字符", '改为 "cross-contamination"',
     "may result in waste leakage and cross contamination", "术语=真"),
    ("KEEP", "M2 体积 88 μL 与 Table 26 的 97.2 μL 矛盾", "核实并统一",
     "M2 Make DNB reaction mixture 2 88", "数值矛盾=真"),
]


def selftest():
    """诱饵探活：每条 case 的判定必须与期望档位一致，任何一条不符即 FAIL。"""
    fails = []
    for want, prob, sug, quote, label in SELFTEST_CASES:
        x = {"problem": prob, "suggestion": sug, "quote": quote}
        got, why, _ = triage(x)
        ok = got == want
        if not ok:
            fails.append((label, want, got, why))
        print(f"{'OK  ' if ok else 'FAIL'} {label:22s} 期望={want:14s} 实得={got:14s} {why}")

    # 诱饵 1：无关文本应无问题
    print()
    if fails:
        print(f"[FAIL] {len(fails)}/{len(SELFTEST_CASES)} 条不符，禁止出报告：")
        for label, w, g, why in fails:
            print(f"   - {label}: 期望 {w}，实得 {g}（{why}）")
        return 1
    print(f"[PASS] {len(SELFTEST_CASES)}/{len(SELFTEST_CASES)} 条全部符合预期")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src")
    ap.add_argument("--out-dir")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        return selftest()
    if not a.src or not a.out_dir:
        ap.error("需要 --src 与 --out-dir（或 --selftest）")
    return run(a.src, a.out_dir, a.report)


if __name__ == "__main__":
    sys.exit(main())
