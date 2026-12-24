# -*- coding: utf-8 -*-
"""报告级门禁：对已生成的 md 报告逐行复核，拦三类硬伤。

为什么要这个脚本（2026-12-17 实测）：
  guard_output.py 只作用于「片段模式 → 结果.jsonl」。同事本次走的是
  「模式 A 完整报告 → 直接出 md」，整条路上没有任何脚本拦截，
  于是 M08（1st/4th Floors 全文 0 次）、待裁定 #15（User mode 全文 0 次）、
  L31（Barcode list 全文 0 次）三处零命中断言全部落进了外发版。

  结论：模式 A / 模式 C 必须也过门禁，且门禁要能直接吃 md。

用法:
  python guard_report.py --md <报告.md> --text <.tmp/<name>_dify/full_text.txt> [--strict]

  默认：打印报告，不通过的行打 ❌，退出码 0（供人看）
  --strict：有任何 ❌ 则退出码 1（供 CI / 出报告前卡口）

检查项（每条问题行）:
  R1 引文逐字存在   反引号内片段（或引号内片段）在空白归一化全文中的命中数必须 > 0
  R1b 拼接引文      R1 未命中时，按省略号/多句拼接切段，若各段分别命中 → 判「拼接」而非「虚构」。
                    区别很重要：拼接只违反「引文须连续」的写作规范，段段有原文；
                    虚构是整段查无此文。两者不能同等定级。
  R2 无外部语料     不得出现 中文版/中文册/知识库/历史批注/批注人姓名/其他料号对照
  R3 无页码定位     不得用 pNN / 印刷页 定位
  R4 一致性断言两侧双证：写了「与…不一致/矛盾」的，被引两段必须各自命中 > 0
"""
import io, re, sys, argparse

EXT = [
    r"中文版本?", r"中文册", r"中文说明书", r"知识库", r"历史批注", r"历史报告",
    r"批注中", r"锚点原文", r"其他型号", r"另一型号", r"其他料号", r"另一市场",
    r"joe", r"tina", r"lancymiao", r"shaolijuan", r"Tina",
]
EXT_RE = [re.compile(p, re.I) for p in EXT]
PAGE_RE = re.compile(r"\bp\d{1,3}\b|印刷\s*p\d+|印刷页")
QUOTE = re.compile(r"`([^`]{3,})`")
INCONS = re.compile(r"不一致|矛盾|不统一|与.{0,16}(?:相比|对比)")

ROWHDR = re.compile(r"^\|\s*([SML]\d{1,3}|[^|]{0,8}?[SML]\d{1,3})\s*\|")


def norm(s):
    s = (s.replace("\u201c", '"').replace("\u201d", '"')
          .replace("\u2018", "'").replace("\u2019", "'")
          .replace("\u00a0", " "))
    return re.sub(r"\s+", " ", s)


def split_quote_zone(body):
    """把「原文引文区」与「建议改法区」切开，只核前者。

    2026-12-17 实测踩到的坑：条目的典型写法是
        `原文片段` 问题说明 → 改为 `建议写法`
    反引号里既有原文、也有建议。若不分段，建议写法必然全文 0 命中，
    整表会被判成大面积虚构（我方 31 条里误判 19 条），门禁直接失去意义。

    约定：第一个 → / -> 之前是原文区（核 R1），之后是建议区（不核）。
    代价是箭头后的原文引文不核——宁可漏核，不可误判。
    """
    m = re.search(r"→|->|＝>|=>", body)
    return (body[:m.start()], body[m.start():]) if m else (body, "")


ROWID = re.compile(r"^(?:(?:严重|重要|一般|中|低|高)\s*)?([SML]\d{1,3})$")


def load_rows(md):
    """抽出三列问题表的数据行（跳表头与分隔行）。

    首列两种写法都要吃：
      `| M01 | ...`                     —— 同事 / 模板 A
      `| 重要 M01 | ...` / `| 一般 L11 |` —— 我方报告的「级别 + 编号」合并列
    2026-12-17 实测：只认纯编号会让「重要 M01」整表解析 0 行，脚本以「未解析到问题行」
    退出，等于对自家报告放行。故用 ROWID 兼容级别前缀。
    """
    rows = []
    for ln in md.splitlines():
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3:
            continue
        if set(cells[0]) <= set("-: "):
            continue
        if cells[0] in ("级别", "编号"):
            continue
        m = ROWID.match(cells[0])
        if not m:
            continue
        rows.append([m.group(1)] + cells[1:])
    return rows


def load_holds(md):
    """抽出「四、待人工裁定」节的表格行。

    必须单独查：2026-12-17 同事 v2.4 的三条串入（与中文版本…相比 / 与知识库…
    不一致）全部藏在待裁定里，正文问题表一条都没有 —— 只查问题表等于放行。
    """
    rows, on = [], False
    for ln in md.splitlines():
        s = ln.strip()
        if s.startswith("#"):
            on = ("待人工裁定" in s) or ("待裁定" in s)
            continue
        if not on or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if (len(cells) < 2 or set(cells[0]) <= set("-: ")
                or cells[0] in ("事项", "编号", "序号", "—", "-", "–")):
            continue
        rows.append(cells)
    return rows


def quote_verdict(q, T):
    """返回 (状态, 说明)。状态: ok / case / splice / fake

    case   = 仅大小写不同（首字母大写化、句首大写），属引文规范问题
    splice = 各句单独能在原文找到，只是中间被截断拼接
    fake   = 至少一个子句在原文找不到

    2026-12-17 补：先剥掉引文首尾的省略号与首尾标点。
    实证：`Store the used sequencing flow cells at room temperature...` 这类
    「截断式引文」把 `...` 写在反引号内，原文当然不含三点，旧版判 fake。
    首尾 `...` 是截断标记，不是被引文字；中间 `...` 才是拼接（交给 R1b）。
    """
    nq = norm(q).strip()
    nq = re.sub(r"^(?:\.{2,}|…)+\s*", "", nq)
    nq = re.sub(r"\s*(?:\.{2,}|…)+$", "", nq).strip()
    nq = nq.strip(" ，,。.；;：:")
    if not nq:
        return "ok", ""
    if nq in T:
        return "ok", ""
    if nq.lower() in T.lower():
        return "case", "仅大小写与原文不同"
    # 按省略号、多句拼接、分号切段
    parts = [p for p in re.split(r"\.{2,}|…|(?<=[a-z0-9\)])\.\s+(?=[A-Z])", nq)]
    parts = [norm(p).strip(" .，,。") for p in parts]
    parts = [p for p in parts if len(p) >= 12]
    if len(parts) >= 2 and all(p.lower() in T.lower() for p in parts):
        return "splice", f"{len(parts)} 段各自命中但非连续，中间有删节"
    return "fake", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()

    md = io.open(args.md, encoding="utf-8").read()
    raw = io.open(args.text, encoding="utf-8", errors="replace").read()
    T = norm(raw)
    rows = load_rows(md)
    if not rows:
        print("未解析到问题行，检查表格首列是否为 M01/L11 这类编号")
        sys.exit(2)

    bad = 0
    splice_n = 0
    fake_n = 0
    print(f"问题行 {len(rows)} 条\n")
    for cells in rows:
        cid, body = cells[0], " | ".join(cells[1:])
        orig_zone, sug_zone = split_quote_zone(body)
        errs, warns = [], []

        # R1 引文逐字存在（区分拼接 / 虚构）—— 只核原文区，不核建议改法
        quotes = [q for q in QUOTE.findall(orig_zone) if len(norm(q)) >= 6]
        for q in quotes:
            st, why = quote_verdict(q, T)
            if st == "splice":
                warns.append(f"R1b 拼接引文「{q[:44]}」— {why}")
            elif st == "case":
                warns.append(f"R1c 大小写不符「{q[:44]}」— {why}")
            elif st == "fake":
                errs.append(f"R1 引文全文 0 命中「{q[:44]}」")

        # R2 外部语料
        for p in EXT_RE:
            m = p.search(body)
            if m and m.group() not in raw:
                errs.append(f"R2 引用外部语料「{m.group()}」")
                break

        # R3 页码
        m = PAGE_RE.search(body)
        if m:
            errs.append(f"R3 页码定位「{m.group()}」")

        # R4 一致性断言两侧双证
        if INCONS.search(body) and len(quotes) >= 2:
            miss = [q for q in quotes if norm(q) not in T]
            if miss and len(miss) == len(quotes):
                errs.append("R4 一致性断言两侧均 0 命中")

        if errs:
            bad += 1
            fake_n += sum(1 for e in errs if e.startswith("R1 "))
            print(f"[{cid}] ❌")
            for e in errs:
                print(f"     {e}")
            for w in warns:
                print(f"     ⚠ {w}")
        elif warns:
            splice_n += 1
            print(f"[{cid}] ⚠")
            for w in warns:
                print(f"     {w}")
        else:
            print(f"[{cid}] ✅ 引文 {len(quotes)} 段全部命中")

    print(f"\n通过 {len(rows)-bad-splice_n} / 待改（拼接·大小写）{splice_n} / 不通过（虚构·串入·页码）{bad}")

    # 待裁定节：只查串入与页码，不查引文连续性（待裁定本就是未定项）
    holds = load_holds(md)
    if holds:
        hbad = 0
        print(f"\n待人工裁定 {len(holds)} 条")
        for cells in holds:
            body = " | ".join(cells[1:]) if len(cells) > 1 else cells[0]
            hits = []
            for p in EXT_RE:
                m = p.search(body)
                if m and m.group() not in raw:
                    hits.append(f"R2 引用外部语料「{m.group()}」")
                    break
            m = PAGE_RE.search(body)
            if m:
                hits.append(f"R3 页码定位「{m.group()}」")
            if hits:
                hbad += 1
                print(f"[{cells[0][:34]}] ❌")
                for h in hits:
                    print(f"     {h}")
        print(f"待裁定串入 {hbad} / {len(holds)}")
        bad += hbad

    if args.strict and bad:
        print("strict 模式：存在不通过项，禁止外发")
        sys.exit(1)


if __name__ == "__main__":
    main()
