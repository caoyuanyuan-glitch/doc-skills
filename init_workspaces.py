# -*- coding: utf-8 -*-
"""一键创建同事本机的工作区目录（审核工作区 / 翻译工作区）。

用法：
  python init_workspaces.py              # 在用户主目录 ~/ 下创建
  python init_workspaces.py --root <路径> # 指定父目录

幂等：已存在的目录不报错、不覆盖任何文件；若两个工作区都已存在则直接跳过、不再创建。
仅创建空目录结构，不写入任何私有配置；审核依据/知识库由作者统一维护在公司系统。
"""
import os
import argparse

# 相对父目录的工作区结构
TREE = {
    "审核工作区": [".tmp", "审核报告"],
    "翻译工作区": ["Source", "Target", "TransStatics"],
}


def print_next_steps(root):
    print("\n完成。后续：")
    print(f"  审核配置：python ~/.workbuddy/skills/dify-mcp-audit-report/scripts/setup.py --workspace \"{os.path.join(root, '审核工作区')}\"")
    print("  审核用法：调用 dify-MCP 审核 <PDF路径>，报告放到 " + os.path.join(root, "审核工作区"))
    print("  翻译用法：用 document-translation 技能把这份文件翻译为英文：<文件路径>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~"),
                    help="父目录，默认为用户主目录 ~")
    args = ap.parse_args()
    root = os.path.abspath(args.root)

    # 两个工作区都已存在则直接跳过，不再重复创建
    existing = [ws for ws in TREE if os.path.isdir(os.path.join(root, ws))]
    if len(existing) == len(TREE):
        print("两个工作区均已存在，无需再建，直接跳过。")
        for ws in TREE:
            print(f"   [已有] {os.path.join(root, ws)}")
        print_next_steps(root)
        return

    for ws, subs in TREE.items():
        ws_path = os.path.join(root, ws)
        created = not os.path.isdir(ws_path)
        os.makedirs(ws_path, exist_ok=True)
        print(f"{'[新建]' if created else '[已有]'} {ws_path}")
        for sub in subs:
            p = os.path.join(ws_path, sub)
            c = not os.path.isdir(p)
            os.makedirs(p, exist_ok=True)
            print(f"   {'[新建]' if c else '[已有]'} {sub}/")

    print_next_steps(root)


if __name__ == "__main__":
    main()
