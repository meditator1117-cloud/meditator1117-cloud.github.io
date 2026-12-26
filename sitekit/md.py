"""Markdown 渲染。

优先使用 markdown-it-py；若环境中不存在，则自动回退到内置的零依赖子集渲染器，
保证 `python build.py` 在任何干净的 Python 3.9+ 环境下都能跑通。
"""
from __future__ import annotations

import html
import math
import re
from typing import List, Tuple

try:  # pragma: no cover - 环境相关
    from markdown_it import MarkdownIt

    _HAS_MARKDOWN_IT = True
except Exception:  # pragma: no cover
    MarkdownIt = None  # type: ignore
    _HAS_MARKDOWN_IT = False


# --------------------------------------------------------------------------- #
# 通用工具
# --------------------------------------------------------------------------- #

_SLUG_STRIP = re.compile(r"[^\w\u4e00-\u9fff\- ]+", re.UNICODE)


def slugify(text: str) -> str:
    """生成标题锚点 ID，保留中文。"""
    text = re.sub(r"<[^>]+>", "", text)
    text = _SLUG_STRIP.sub("", text).strip().lower()
    text = re.sub(r"[\s_]+", "-", text)
    return text or "section"


def _escape(text: str) -> str:
    return html.escape(text, quote=True)


# --------------------------------------------------------------------------- #
# 内置渲染器（回退路径）
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^```+\s*([A-Za-z0-9_+-]*)\s*$")
_UL_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_OL_RE = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_QUOTE_RE = re.compile(r"^\s*>\s?(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$")
_EXT_RE = re.compile(r"^!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+\"([^\"]*)\")?\s*\)$")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+\"([^\"]*)\")?\s*\)")
_AUTOLINK_RE = re.compile(r"(?<![\w@/])(https?://[^\s<>\"']+)")


def _inline(text: str) -> str:
    """行内元素渲染：代码 > 图片 > 链接 > 自动链接 > 强调。"""
    text = _escape(text)
    stash: List[str] = []

    def _keep_code(m: re.Match) -> str:
        stash.append(m.group(1))
        return f"\x00c{len(stash) - 1}\x00"

    text = re.sub(r"`([^`]+)`", _keep_code, text)

    def _img(m: re.Match) -> str:
        alt, src, title = m.group(1), m.group(2), m.group(3)
        t = f' title="{title}"' if title else ""
        return f'<img src="{src}" alt="{alt}"{t} loading="lazy">'

    def _link(m: re.Match) -> str:
        label, href, title = m.group(1), m.group(2), m.group(3)
        t = f' title="{title}"' if title else ""
        ext = ' target="_blank" rel="noopener noreferrer"' if href.startswith("http") else ""
        return f'<a href="{href}"{t}{ext}>{label}</a>'

    text = _EXT_RE.sub(_img, text)
    text = _LINK_RE.sub(_link, text)
    text = _AUTOLINK_RE.sub(lambda m: f'<a href="{m.group(1)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>', text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"~~(.+?)~~", r"<del>\1</del>", text)

    text = re.sub(
        r"\x00c(\d+)\x00",
        lambda m: f"<code>{stash[int(m.group(1))]}</code>",
        text,
    )
    return text


def _render_table(rows: List[str]) -> str:
    def cells(row: str) -> List[str]:
        row = row.strip()
        if row.startswith("|"):
            row = row[1:]
        if row.endswith("|"):
            row = row[:-1]
        return [c.strip() for c in row.split("|")]

    header = cells(rows[0])
    body = [cells(r) for r in rows[2:]]
    out = ["<table><thead><tr>"]
    out += [f"<th>{_inline(c)}</th>" for c in header]
    out.append("</tr></thead><tbody>")
    for row in body:
        out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _render_list(block: str) -> str:
    """支持两级嵌套的有序/无序列表。"""
    lines = [ln for ln in block.split("\n") if ln.strip()]
    if not lines:
        return ""

    items: List[dict] = []
    for ln in lines:
        m = _UL_RE.match(ln)
        ordered = False
        if m:
            indent, content = len(m.group(1)), m.group(2)
        else:
            m = _OL_RE.match(ln)
            indent, content = len(m.group(1)), m.group(3)
            ordered = True
        level = 0 if indent < 2 else 1
        if items and items[-1]["level"] < level:
            items[-1]["children"].append({"text": content, "level": level, "children": []})
        else:
            items.append({"text": content, "level": level, "children": [], "ordered": ordered})

    def build(nodes: List[dict], ordered: bool) -> str:
        tag = "ol" if ordered else "ul"
        parts = [f"<{tag}>"]
        for node in nodes:
            kids = node["children"]
            inner = f'<li>{_inline(node["text"])}'
            if kids:
                inner += build(kids, False)
            inner += "</li>"
            parts.append(inner)
        parts.append(f"</{tag}>")
        return "".join(parts)

    # 顶层可能有多个不同类型的列表块，简单合并处理
    result = []
    idx = 0
    while idx < len(items):
        group = [items[idx]]
        ordered = bool(items[idx].get("ordered"))
        idx += 1
        while idx < len(items) and items[idx]["level"] == 0 and bool(items[idx].get("ordered")) == ordered:
            group.append(items[idx])
            idx += 1
        result.append(build(group, ordered))
    return "".join(result)


def _fallback_render(text: str) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out: List[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]

        m = _FENCE_RE.match(line.strip())
        if m:
            lang = m.group(1)
            i += 1
            buf: List[str] = []
            while i < n and not _FENCE_RE.match(lines[i].strip()):
                buf.append(lines[i])
                i += 1
            i += 1
            cls = f' class="language-{lang}"' if lang else ""
            out.append(f"<pre><code{cls}>{_escape(chr(10).join(buf))}</code></pre>")
            continue

        if not line.strip():
            i += 1
            continue

        m = _HEADING_RE.match(line)
        if m:
            level = len(m.group(1))
            txt = m.group(2).strip()
            out.append(f"<h{level}>{_inline(txt)}</h{level}>")
            i += 1
            continue

        if _HR_RE.match(line):
            out.append("<hr>")
            i += 1
            continue

        if _QUOTE_RE.match(line):
            buf = []
            while i < n and _QUOTE_RE.match(lines[i]):
                buf.append(_QUOTE_RE.match(lines[i]).group(1))
                i += 1
            out.append("<blockquote>\n" + _fallback_render("\n".join(buf)) + "\n</blockquote>")
            continue

        if "|" in line and i + 1 < n and _TABLE_SEP_RE.match(lines[i + 1]):
            buf = [lines[i], lines[i + 1]]
            i += 2
            while i < n and "|" in lines[i] and lines[i].strip():
                buf.append(lines[i])
                i += 1
            out.append(_render_table(buf))
            continue

        if _UL_RE.match(line) or _OL_RE.match(line):
            buf = []
            while i < n:
                cur = lines[i]
                if not cur.strip():
                    nxt = lines[i + 1] if i + 1 < n else ""
                    if _UL_RE.match(nxt) or _OL_RE.match(nxt):
                        break
                    i += 1
                    continue
                if _UL_RE.match(cur) or _OL_RE.match(cur):
                    buf.append(cur)
                    i += 1
                    continue
                if cur.startswith(("  ", "\t")) and buf:
                    buf.append(cur)
                    i += 1
                    continue
                break
            out.append(_render_list("\n".join(buf)))
            continue

        buf = []
        while i < n and lines[i].strip():
            cur = lines[i]
            if _HEADING_RE.match(cur) or _FENCE_RE.match(cur.strip()) or _UL_RE.match(cur) or _OL_RE.match(cur) or _QUOTE_RE.match(cur):
                break
            buf.append(cur.strip())
            i += 1
        if buf:
            out.append("<p>" + _inline(" ".join(buf)) + "</p>")
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# 对外接口
# --------------------------------------------------------------------------- #

_H_TAG_RE = re.compile(r"<h([1-6])>(.*?)</h\1>", re.S)


def _add_heading_ids(html_text: str) -> Tuple[str, List[dict]]:
    """为标题补 ID，并返回目录。"""
    used: dict = {}
    toc: List[dict] = []

    def repl(m: re.Match) -> str:
        level = int(m.group(1))
        inner = m.group(2)
        plain = re.sub(r"<[^>]+>", "", inner)
        base = slugify(plain)
        count = used.get(base, 0)
        used[base] = count + 1
        hid = base if count == 0 else f"{base}-{count}"
        toc.append({"level": level, "title": plain, "id": hid})
        return f'<h{level} id="{hid}">{inner}</h{level}>'

    return _H_TAG_RE.sub(repl, html_text), toc


def render(text: str) -> Tuple[str, List[dict]]:
    """渲染 Markdown，返回 (html, toc)。"""
    if _HAS_MARKDOWN_IT:
        md = MarkdownIt("commonmark", {"html": True, "linkify": False, "typographer": False})
        md.enable("table").enable("strikethrough")
        raw = md.render(text)
    else:
        raw = _fallback_render(text)
    return _add_heading_ids(raw)


def reading_time(text: str) -> int:
    """估算阅读时长（分钟）：中文按 300 字/分钟，英文按 200 词/分钟。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9']+", text))
    minutes = cjk / 300.0 + words / 200.0
    return max(1, math.ceil(minutes))