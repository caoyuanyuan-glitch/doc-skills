# -*- coding: utf-8 -*-
"""一键配置：别人拷走 skill 目录后跑这一条，自动生成 config.md。

用法:
  python scripts/setup.py                      # 自动探测
  python scripts/setup.py --workspace <路径>   # 工作区不自动识别时手指定
  python scripts/setup.py --tool 文档审核测试   # 工具名不同则指定

自动探测：
  - Python：当前解释器（须已装 PyMuPDF，否则提示）
  - 工作区：当前目录向上找含「审核依据」子目录的层；找不到则用当前目录
  - MCP URL：~/.workbuddy/mcp.json 里含 dify 的 server
  - 模板/统计脚本/误报库/批注：在工作区里按文件名模式找
"""
import os, sys, json, glob, argparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def find_workspace(start):
    d = os.path.abspath(start)
    for _ in range(6):
        if os.path.isdir(os.path.join(d, "审核依据")):
            return d
        parent = os.path.dirname(d)
        if parent == d: break
        d = parent
    return os.path.abspath(start)

def find_mcp_url():
    p = os.path.expanduser("~/.workbuddy/mcp.json")
    if os.path.exists(p):
        try:
            for name, cfg in json.load(open(p, encoding="utf-8")).get("mcpServers", {}).items():
                if "dify" in name.lower() and cfg.get("url"):
                    return name, cfg["url"]
        except Exception:
            pass
    return None, None

def newest(pattern, base):
    hits = glob.glob(os.path.join(base, pattern))
    return max(hits, key=os.path.getmtime) if hits else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--tool", default="文档审核测试")
    ap.add_argument("--name", default="")
    args = ap.parse_args()

    ws = os.path.abspath(args.workspace) if args.workspace else find_workspace(os.getcwd())
    basis = os.path.join(ws, "审核依据")
    srv, url = find_mcp_url()

    # PyMuPDF 检查
    try:
        import fitz
        py_ok = True
    except ImportError:
        py_ok = False

    tpl = newest("report_template_*.md", basis) or newest("审核报告模板_*.md", basis)
    stat = newest("audit_report_stats.py", basis)
    fp = newest("误报过滤规则库_v*.md", ws)
    ann = newest("annotations.txt", os.path.join(ws, "audit_*"))

    def disp(p): return f"`{p}`" if p else "（未找到，按实际情况补）"

    name = args.name or os.path.basename(os.path.expanduser("~"))
    lines = [
        f"# dify-mcp-audit-report 配置（使用者：{name}）", "",
        "> 本文件由 `scripts/setup.py` 生成。换机器重跑 setup 或手改本文件，不改 SKILL.md 正文。", "",
        f"- MCP 工具名：{args.tool}",
        f"- MCP server：{srv or '（未找到，检查 ~/.workbuddy/mcp.json）'}",
        f"- MCP endpoint：{disp(url)}（脚本自动从 mcp.json 读，无需手填）",
        f"- 审核工作区：{disp(ws)}",
        f"  - 模板/规范目录：{disp(basis)}（取 mtime 最新模板）",
        f"  - 临时目录：{disp(os.path.join(ws, '.tmp'))}",
        f"  - 报告目录：{disp(os.path.join(ws, '审核报告'))}",
        f"- Python（含 PyMuPDF）：`{sys.executable}`{'  ✓' if py_ok else '  ✗ 缺 PyMuPDF，先 pip install pymupdf'}",
        f"- 统计校验脚本：{disp(stat)}",
        f"- 误报规则库：{disp(fp)}（按 mtime 取新）",
        f"- 人工批注：{disp(ann)}", "",
        "## 本机备注",
        "- 模板多版本并存时按 mtime 取新；SYSTEM 提示词里的完整报告模板同为权威。",
        "- 知识库在 Dify 端（七维度规范/错误清单/风格指南），本 skill 的 references 仅兜底，冲突时以知识库为准。",
    ]
    out = os.path.join(ROOT, "config.md")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    print(f"已生成: {out}")
    print(f"  工作区 : {ws}")
    print(f"  MCP    : {srv or '未找到'} / {url or '未找到'}")
    print(f"  Python : {sys.executable} ({'OK' if py_ok else '缺 PyMuPDF'})")
    print(f"  模板   : {tpl or '未找到'}")
    print(f"  校验脚本: {stat or '未找到'}")
    missing = [n for n, v in [("MCP", url), ("模板", tpl), ("校验脚本", stat)] if not v]
    if missing or not py_ok:
        print("WARN: 缺 " + ", ".join(missing + ([] if py_ok else ["PyMuPDF"])) + "，按提示补齐后再用")
    else:
        print("READY: 直接说「调用 dify-MCP 审核 XX 文件」即可")

if __name__ == "__main__":
    main()
