#!/usr/bin/env python3
"""一稿多发：把一篇站内文章拆成各平台的发布初稿。

用法:
    python scripts/distribute.py content/posts/xxx.md
    python scripts/distribute.py content/posts/xxx.md --url https://your.site/posts/xxx/
    python scripts/distribute.py content/posts/xxx.md --out drafts/xxx.md
    python scripts/distribute.py content/posts/xxx.md --platform x

只依赖标准库。输出是**初稿**，语气和开头钩子仍需手动调整。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitekit import frontmatter as fm  # noqa: E402

X_LIMIT = 280  # 按 CJK 记 2 权重估算

PLATFORMS = ["x", "jike", "xiaohongshu", "zhihu", "newsletter"]


# --------------------------------------------------------------------------- #
# 解析
# --------------------------------------------------------------------------- #

def split_sections(body: str) -> list[tuple[int, str, list[str]]]:
    """按标题切分正文，返回 [(层级, 标题, 段落列表)]。h2=2，h3=3。"""
    lines = body.split("\n")
    sections: list[tuple[int, str, list[str]]] = [(0, "引子", [])]
    buf: list[str] = []
    in_code = False
    for line in lines:
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{2,3})\s+(.*)$", line)
        if m:
            if buf:
                # 把内容填进当前小节，而不是新建一个小节
                sections[-1] = (sections[-1][0], sections[-1][1], buf)
                buf = []
            sections.append((len(m.group(1)), m.group(2).strip(), []))
            continue
        if line.strip():
            buf.append(line.strip())
    if buf:
        sections[-1] = (sections[-1][0], sections[-1][1], buf)
    return [x for x in sections if x[2] or x[1] != "引子"]


def h2_only(sections) -> list[tuple[str, list[str]]]:
    """只保留二级标题，用于图文清单、目录型输出。"""
    return [(head, paras) for level, head, paras in sections if level == 2]


def clean_paragraphs(lines: list[str]) -> list[str]:
    out = []
    for ln in lines:
        # 去掉列表符号、引用符号、加粗
        ln = re.sub(r"^[-*+]\s+", "", ln)
        ln = re.sub(r"^>\s*", "", ln)
        ln = re.sub(r"\*\*(.+?)\*\*", r"\1", ln)
        ln = re.sub(r"`([^`]+)`", r"\1", ln)
        ln = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", ln)
        ln = ln.strip()
        if not ln:
            continue
        # 形如「目标很明确：」的引导句，后面跟的是代码块或列表，单独留着没意义
        if ln.endswith(("：", ":")) and len(ln) < 40:
            continue
        out.append(ln)
    return out


def first_sentences(lines: list[str], limit: int = 12) -> list[str]:
    sents: list[str] = []
    for ln in lines:
        for s in re.split(r"(?<=[。！？!?])", ln):
            s = s.strip()
            if s:
                sents.append(s)
        if len(sents) >= limit:
            break
    return sents[:limit]


def weighted_len(text: str) -> int:
    """Twitter 权重：CJK 记 2，其余记 1。"""
    return sum(2 if "\u4e00" <= ch <= "\u9fff" else 1 for ch in text)


def split_for_x(text: str, limit: int = X_LIMIT) -> list[str]:
    """把一段文字切成多条推文（在句号、问号或换行处断）。"""
    sents = [s.strip() for s in re.split(r"(?<=[。！？!?])|\n+", text) if s.strip()]
    chunks: list[str] = []
    cur = ""
    for s in sents:
        s = s.strip()
        if not s:
            continue
        candidate = (cur + s).strip()
        if weighted_len(candidate) <= limit:
            cur = candidate
        else:
            if cur:
                chunks.append(cur)
            while weighted_len(s) > limit:
                cut = max(i for i, ch in enumerate(s) if weighted_len(s[:i]) <= limit) or limit
                chunks.append(s[:cut])
                s = s[cut:].strip()
            cur = s
    if cur:
        chunks.append(cur)
    return chunks


# --------------------------------------------------------------------------- #
# 各平台生成
# --------------------------------------------------------------------------- #

def gen_x(title: str, summary: str, sections, url: str) -> str:
    """把文章打包成一条线程：结论前置，每条独立成立。"""
    units: list[str] = [f"{title}\n\n{summary}"]
    for level, head, paras in sections:
        sents = first_sentences(clean_paragraphs(paras), 2)
        if not sents:
            continue
        if level == 0:
            units.append("".join(sents))
        else:
            units.append(f"**{head}**\n" + "".join(sents))
    units.append("你们踩过类似的坑吗？说说你们的做法。")

    tweets: list[str] = []
    cur = ""
    for unit in units:
        candidate = (cur + "\n\n" + unit) if cur else unit
        if weighted_len(candidate) <= X_LIMIT:
            cur = candidate
            continue
        if cur:
            tweets.append(cur)
            cur = ""
        if weighted_len(unit) <= X_LIMIT:
            cur = unit
        else:
            parts = split_for_x(unit, X_LIMIT)
            tweets.extend(parts[:-1])
            cur = parts[-1] if parts else ""
    if cur:
        tweets.append(cur)
    tweets = tweets[:9] or [title]

    lines = ["## X / Twitter —— 线程", ""]
    total = len(tweets)
    for i, tweet in enumerate(tweets, start=1):
        lines.append(f"**{i}/{total}**")
        lines.append(tweet)
        if i == total and url:
            lines.append("")
            lines.append(url)
        lines.append("")
    lines.append("> 提示：第 1 条必须能独立成立。把结论或反常识观点放到最前面。")
    return "\n".join(lines)


def gen_jike(title: str, summary: str, sections, url: str) -> str:
    lines = ["## 即刻 —— 长贴", "", f"（标题）{title}", ""]
    lines.append(summary)
    lines.append("")
    for head, paras in h2_only(sections)[:6]:
        paras = clean_paragraphs(paras)
        if not paras:
            continue
        lines.append(f"**{head}**")
        lines.append("")
        for p in paras[:4]:
            lines.append(p)
        lines.append("")
    if url:
        lines.append(f"全文（带代码和目录）：{url}")
        lines.append("")
    lines.append("（结尾留一个开放问题，比如「你们踩过类似的坑吗？」）")
    return "\n".join(lines)


def gen_xiaohongshu(title: str, summary: str, sections, url: str) -> str:
    lines = ["## 小红书 —— 图文笔记", ""]
    lines.append("**标题（3 个候选钩子）**")
    hooks = [
        f"{title[:16]}：{summary[:30]}…",
        "这个方法让我省下了大把时间",
        f"踩了坑才知道：{title[:20]}",
    ]
    for h in hooks:
        lines.append(f"- {h}")
    lines.append("")
    lines.append("**封面文字（≤ 12 字）**")
    lines.append(f"- {title[:12]}")
    lines.append("")
    lines.append("**图文清单（按顺序配图）**")
    for i, (head, paras) in enumerate(h2_only(sections)[:7], start=1):
        detail = ""
        sents = first_sentences(clean_paragraphs(paras), 1)
        if sents:
            detail = "：" + sents[0]
        lines.append(f"{i}. 图{i} — {head}{detail}")
    lines.append("")
    lines.append("**正文**")
    lines.append(summary)
    lines.append("")
    lines.append(f"完整过程在主页链接 → {url}" if url else "完整过程见主页链接")
    lines.append("")
    lines.append("（结尾提问）你们还想要什么工具？")
    return "\n".join(lines)


def gen_zhihu(title: str, summary: str, sections, url: str) -> str:
    lines = ["## 知乎 —— 回答体", ""]
    lines.append(f"**问题占位**（把标题改写成问题形式）")
    lines.append(f"- {title}？")
    lines.append("")
    lines.append("**结论前置（第一句要说清结论）**")
    lines.append(f"{summary}")
    lines.append("")
    lines.append("**正文骨架**")
    for head, paras in h2_only(sections):
        paras = clean_paragraphs(paras)
        if not paras:
            continue
        lines.append(f"- {head}")
        for p in paras[:2]:
            lines.append(f"  - {p[:60]}…")
    lines.append("")
    lines.append("**结尾**")
    lines.append("（强调专业性：说明信息来源和适用边界，不做营销）")
    if url:
        lines.append(f"参考：{url}")
    return "\n".join(lines)


def gen_newsletter(title: str, summary: str, sections, url: str) -> str:
    lines = ["## 邮件 / 私域 —— 摘要", ""]
    lines.append(f"**主题** {title}")
    lines.append("")
    lines.append(f"**摘要（3 行）**")
    sents = first_sentences([summary], 2)
    lines.append(summary)
    lines.append("")
    for head, paras in h2_only(sections)[:2]:
        s = first_sentences(clean_paragraphs(paras), 1)
        if s:
            lines.append(f"{head}：{s[0]}")
    lines.append("")
    if url:
        lines.append(f"阅读全文 → {url}")
    return "\n".join(lines)


GENERATORS = {
    "x": gen_x,
    "jike": gen_jike,
    "xiaohongshu": gen_xiaohongshu,
    "zhihu": gen_zhihu,
    "newsletter": gen_newsletter,
}


def main() -> int:
    ap = argparse.ArgumentParser(description="生成各平台发布初稿")
    ap.add_argument("path", help="文章 markdown 路径")
    ap.add_argument("--url", default="", help="站内原文链接")
    ap.add_argument("--platform", default="", help=f"只生成指定平台：{', '.join(PLATFORMS)}")
    ap.add_argument("--out", default="", help="输出到文件（默认打印到终端）")
    args = ap.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"❌ 文件不存在: {path}")
        return 1

    meta, body = fm.parse(path.read_text(encoding="utf-8"))
    title = meta.get("title") or path.stem
    summary = meta.get("summary") or ""
    sections = split_sections(body)

    url = args.url
    if not url:
        slug = meta.get("slug") or path.stem
        url = f"/posts/{slug}/"

    targets = [args.platform] if args.platform else PLATFORMS
    chunks = []
    for name in targets:
        fn = GENERATORS.get(name)
        if fn is None:
            print(f"❌ 未知平台: {name}（可选：{', '.join(PLATFORMS)}）")
            return 1
        chunks.append(fn(title, summary, sections, url))

    text = "\n\n" + ("\n" + "-" * 60 + "\n\n").join(chunks)
    header = (
        f"# 分发初稿：{title}\n\n"
        f"来源：{path}\n"
        f"站内链接：{url}\n\n"
        f"> 这是机器生成的初稿。发布前请手动改三处：开头钩子、语气、结尾问题。\n\n"
    )
    out = header + text + "\n"

    if args.out:
        outp = Path(args.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(out, encoding="utf-8")
        print(f"✅ 已生成 {outp}")
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())