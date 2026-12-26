#!/usr/bin/env python3
"""构建个人品牌站点。

用法:
    python build.py                # 构建到 dist/
    python build.py --drafts       # 连草稿一起构建
    python build.py --out public   # 输出到别的目录
    python build.py --serve        # 构建后本地起一个预览服务
    python build.py --check        # 只校验内容，不产出文件
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sitekit.site import build, load_content  # noqa: E402


def check_content() -> int:
    """校验内容 frontmatter，报告常见问题。"""
    problems: list[str] = []
    content = load_content(include_drafts=True)

    for kind, items in content.items():
        for item in items:
            where = f"{kind}: {item['path'].relative_to(ROOT)}"
            if not item["title"] or item["title"] == item["slug"]:
                problems.append(f"{where} 缺少 title")
            if kind == "post" and not item["date"]:
                problems.append(f"{where} 缺少 date（文章需要日期排序）")
            if kind == "post" and not item["summary"]:
                problems.append(f"{where} 缺少 summary（列表页和 SEO 会用到）")
            if kind == "project":
                links = item["links"] or {}
                if not isinstance(links, dict):
                    problems.append(f"{where} links 必须是键值对")
                elif not links.get("github") and not links.get("demo"):
                    problems.append(f"{where} 建议至少给一个 github / demo 链接")
            if kind == "post" and item["draft"]:
                problems.append(f"{where} 是草稿（不会出现在正式站点）")

    if problems:
        print("⚠️  发现 %d 个内容问题：" % len(problems))
        for p in problems:
            print("  - " + p)
        return 1
    print("✅ 内容校验通过")
    return 0


def serve(out: Path, port: int) -> None:
    import functools
    import http.server
    import socketserver

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
    handler.extensions_map.setdefault(".html", "text/html; charset=utf-8")
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        print(f"👀 预览地址: http://127.0.0.1:{port}/  (Ctrl+C 退出)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止")


def main() -> int:
    ap = argparse.ArgumentParser(description="构建个人品牌站点")
    ap.add_argument("--out", default="dist", help="输出目录（默认 dist）")
    ap.add_argument("--drafts", action="store_true", help="包含草稿")
    ap.add_argument("--no-clean", action="store_true", help="不清理输出目录")
    ap.add_argument("--serve", action="store_true", help="构建后启动本地预览")
    ap.add_argument("--port", type=int, default=8000, help="预览端口（默认 8000）")
    ap.add_argument("--check", action="store_true", help="只校验内容")
    args = ap.parse_args()

    if args.check:
        return check_content()

    out = build(include_drafts=args.drafts, out_dir=ROOT / args.out, clean=not args.no_clean)
    total = sum(1 for _ in out.rglob("*") if _.is_file())
    print(f"✅ 构建完成 → {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}  ({total} 个文件)")
    if args.serve:
        serve(out, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())