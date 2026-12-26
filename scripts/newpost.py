#!/usr/bin/env python3
"""新建文章 / 项目骨架。

用法:
    python scripts/newpost.py post "标题"
    python scripts/newpost.py post "标题" --tags 独立开发,复盘 --summary "一句话摘要"
    python scripts/newpost.py project "标题" --stack Python,SQLite
    python scripts/newpost.py page "标题"
"""
from __future__ import annotations

import argparse
import datetime as _dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CONTENT = ROOT / "content"

POST_TEMPLATE = """---
title: {title}
date: {date}
summary: {summary}
tags: [{tags}]
---

## 小标题

在这里开始写。写完删掉这行。

> 提示：front matter 里的 `tags` 用来自动生成标签页，`summary` 出现在列表页和搜索结果里。
"""

PROJECT_TEMPLATE = """---
title: {title}
date: {date}
summary: {summary}
status: 进行中
featured: false
order: 100
stack: [{stack}]
links:
  github: ""
  demo: ""
---

## 起因

为什么做这个项目？解决谁的什么问题？

## 做了什么

- 功能一
- 功能二

## 技术选择

关键决策和代价。

## 学到什么

复盘。写清楚「如果重来一次会怎么做」。
"""

PAGE_TEMPLATE = """---
title: {title}
summary: {summary}
order: 100
---

## 小标题

内容。
"""


def slugify(title: str) -> str:
    s = title.strip().lower()
    s = re.sub(r"[^\w\u4e00-\u9fff]+", "-", s)
    return s.strip("-") or "untitled"


def main() -> int:
    ap = argparse.ArgumentParser(description="新建内容骨架")
    ap.add_argument("kind", choices=["post", "project", "page"], help="内容类型")
    ap.add_argument("title", help="标题")
    ap.add_argument("--summary", default="", help="一句话摘要")
    ap.add_argument("--tags", default="", help="标签，逗号分隔")
    ap.add_argument("--stack", default="", help="技术栈，逗号分隔（仅 project）")
    ap.add_argument("--slug", default="", help="自定义文件名")
    ap.add_argument("--force", action="store_true", help="覆盖已存在的文件")
    args = ap.parse_args()

    folder = CONTENT / {"post": "posts", "project": "projects", "page": "pages"}[args.kind]
    folder.mkdir(parents=True, exist_ok=True)

    slug = args.slug or slugify(args.title)
    path = folder / f"{slug}.md"
    if path.exists() and not args.force:
        print(f"❌ 文件已存在: {path.relative_to(ROOT)}  （加 --force 覆盖）")
        return 1

    tmpl = {"post": POST_TEMPLATE, "project": PROJECT_TEMPLATE, "page": PAGE_TEMPLATE}[args.kind]
    body = tmpl.format(
        title=args.title,
        date=_dt.date.today().isoformat(),
        summary=args.summary or "（待补充：一句话说明这条内容讲什么）",
        tags=", ".join(t.strip() for t in args.tags.split(",") if t.strip()),
        stack=", ".join(t.strip() for t in args.stack.split(",") if t.strip()),
    )
    path.write_text(body, encoding="utf-8")

    print(f"✅ 已创建 {path.relative_to(ROOT)}")
    print(f"   接下来：编辑内容 → python build.py --serve")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())