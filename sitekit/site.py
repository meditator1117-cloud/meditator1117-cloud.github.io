"""站点构建管线：读取 content/ → 渲染 Markdown → 套模板 → 输出 dist/。"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
from email.utils import format_datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import frontmatter as fm
from . import md
from .tmpl import Template

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
TEMPLATES = ROOT / "templates"
STATIC = ROOT / "static"

DEFAULTS: Dict[str, Any] = {
    "name": "你的名字",
    "tagline": "一句话说明你是谁、你在做什么",
    "description": "个人品牌站点简介，会用于 SEO 与社交卡片。",
    "url": "",
    "lang": "zh-CN",
    "email": "",
    "avatar": "",
    "social": {},
    "featured_projects": 3,
    "recent_posts": 5,
    "posts_per_page": 10,
    "projects_per_page": 12,
    "copyright": "",
}


# --------------------------------------------------------------------------- #
# 配置与内容加载
# --------------------------------------------------------------------------- #

def load_config() -> Dict[str, Any]:
    cfg = dict(DEFAULTS)
    path = CONTENT / "site.json"
    if path.exists():
        try:
            cfg.update(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"content/site.json 解析失败: {exc}")
    return cfg


def _load_dir(folder: Path, kind: str) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    if not folder.exists():
        return items
    for path in sorted(folder.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = fm.parse(raw)
        date = fm.to_date(meta.get("date"))
        slug = meta.get("slug") or path.stem
        item = {
            "kind": kind,
            "slug": slug,
            "meta": meta,
            "body": body,
            "title": meta.get("title") or slug,
            "summary": meta.get("summary") or "",
            "tags": meta.get("tags") or [],
            "date": date,
            "date_str": date.strftime("%Y-%m-%d") if date else "",
            "draft": bool(meta.get("draft", False)),
            "links": meta.get("links") or {},
            "stack": meta.get("stack") or [],
            "featured": bool(meta.get("featured", False)),
            "order": meta.get("order", 100),
            "status": meta.get("status") or "",
            "cover": meta.get("cover") or "",
            "path": path,
        }
        items.append(item)
    return items


def load_content(include_drafts: bool = False) -> Dict[str, List[Dict[str, Any]]]:
    posts = _load_dir(CONTENT / "posts", "post")
    projects = _load_dir(CONTENT / "projects", "project")
    pages = _load_dir(CONTENT / "pages", "page")

    if not include_drafts:
        posts = [p for p in posts if not p["draft"]]
        projects = [p for p in projects if not p["draft"]]

    posts.sort(key=lambda p: (p["date"] or _dt.date.min, p["slug"]), reverse=True)
    projects.sort(key=lambda p: (p["order"], -(p["date"] or _dt.date.min).toordinal()))
    pages.sort(key=lambda p: p["order"])
    return {"posts": posts, "projects": projects, "pages": pages}


# --------------------------------------------------------------------------- #
# 模板渲染
# --------------------------------------------------------------------------- #

class Renderer:
    def __init__(self) -> None:
        self._cache: Dict[str, Template] = {}

    def get(self, name: str) -> Template:
        if name not in self._cache:
            path = TEMPLATES / name
            if not path.exists():
                raise SystemExit(f"缺少模板: {path}")
            self._cache[name] = Template(path.read_text(encoding="utf-8"), name)
        return self._cache[name]

    def render(self, name: str, ctx: Dict[str, Any]) -> str:
        return self.get(name).render(**ctx)


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #

def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _url(cfg: Dict[str, Any], path: str) -> str:
    base = (cfg.get("url") or "").rstrip("/")
    return f"{base}{path}" if base else path


def _nav_items(cfg: Dict[str, Any], pages: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    items = [
        {"title": "首页", "url": "/", "key": "home"},
        {"title": "项目", "url": "/projects/", "key": "projects"},
        {"title": "文章", "url": "/posts/", "key": "posts"},
    ]
    for page in pages:
        if page["meta"].get("nav", True):
            items.append({"title": page["title"], "url": f"/{page['slug']}/", "key": page["slug"]})
    return items


def _tags_of(items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    mapping: Dict[str, List[Dict[str, Any]]] = {}
    for item in items:
        for tag in item["tags"]:
            tag = str(tag).strip()
            if not tag:
                continue
            mapping.setdefault(tag, []).append(item)
    for tag in mapping:
        mapping[tag].sort(key=lambda p: (p["date"] or _dt.date.min), reverse=True)
    return dict(sorted(mapping.items(), key=lambda kv: (-len(kv[1]), kv[0])))


def _social_links(cfg: Dict[str, Any]) -> List[Dict[str, str]]:
    labels = {
        "github": "GitHub",
        "x": "X / Twitter",
        "twitter": "X / Twitter",
        "zhihu": "知乎",
        "bilibili": "B站",
        "xiaohongshu": "小红书",
        "jike": "即刻",
        "weibo": "微博",
        "email": "邮箱",
        "rss": "RSS",
    }
    out = []
    social = cfg.get("social") or {}
    for key, url in social.items():
        if not url:
            continue
        url = str(url).strip()
        if key == "email" and "@" in url and not url.startswith("mailto:"):
            url = f"mailto:{url}"
        out.append({"key": key, "title": labels.get(key, key), "url": url})
    if cfg.get("email") and not any(x["key"] == "email" for x in out):
        out.append({"key": "email", "title": "邮箱", "url": f"mailto:{cfg['email']}"})
    return out


# --------------------------------------------------------------------------- #
# 构建
# --------------------------------------------------------------------------- #

def build(include_drafts: bool = False, out_dir: Path | None = None, clean: bool = True) -> Path:
    cfg = load_config()
    content = load_content(include_drafts)
    posts, projects, pages = content["posts"], content["projects"], content["pages"]
    renderer = Renderer()
    out = Path(out_dir) if out_dir else ROOT / "dist"

    if clean and out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)

    nav = _nav_items(cfg, pages)
    social = _social_links(cfg)
    tag_map = _tags_of(posts + projects)

    base_ctx = {
        "site": cfg,
        "nav": nav,
        "social": social,
        "year": _dt.date.today().year,
        "content": "",
        "page": "",
        "description": cfg.get("description", ""),
        "canonical": "",
        "og_type": "website",
        "extra_head": "",
        "og_image": "",
    }

    def page_html(template: str, ctx: Dict[str, Any]) -> str:
        merged = dict(base_ctx)
        merged.update(ctx)
        content_html = renderer.render(template, merged)
        merged["content"] = content_html
        return renderer.render("base.html", merged)

    written: List[str] = []

    # --- 首页 ---
    featured = [p for p in projects if p["featured"]][: int(cfg.get("featured_projects") or 3)]
    if not featured:
        featured = projects[: int(cfg.get("featured_projects") or 3)]
    recent = posts[: int(cfg.get("recent_posts") or 5)]
    html = page_html("index.html", {
        "page": "home",
        "title": f"{cfg['name']} · {cfg['tagline']}",
        "description": cfg.get("description", ""),
        "canonical": _url(cfg, "/"),
        "featured": featured,
        "recent": recent,
        "projects": projects,
        "tags": tag_map,
        "posts": posts,
    })
    _write(out / "index.html", html)
    written.append("/")

    # --- 文章列表 ---
    per_page = int(cfg.get("posts_per_page") or 10)
    pages_of_posts = [posts[i : i + per_page] for i in range(0, len(posts), per_page)] or [[]]
    for idx, chunk in enumerate(pages_of_posts, start=1):
        suffix = "" if idx == 1 else f"page/{idx}/"
        url = f"/posts/{suffix}"
        html = page_html("list.html", {
            "page": "posts",
            "title": f"文章 · {cfg['name']}",
            "description": "关于项目、思考与个人故事的文章。",
            "canonical": _url(cfg, url),
            "heading": "文章",
            "subheading": "项目复盘、技术笔记与个人故事。",
            "items": chunk,
            "item_kind": "post",
            "base_url": "/posts/",
            "pagination": {
                "prev": f"/posts/page/{idx - 1}/" if idx > 1 else "",
                "next": f"/posts/page/{idx + 1}/" if idx < len(pages_of_posts) else "",
                "current": idx,
                "total": len(pages_of_posts),
            },
            "all_tags": tag_map,
        })
        _write(out / "posts" / suffix / "index.html", html)
        written.append(url)

    # --- 项目列表 ---
    per_page = int(cfg.get("projects_per_page") or 12)
    chunks = [projects[i : i + per_page] for i in range(0, len(projects), per_page)] or [[]]
    for idx, chunk in enumerate(chunks, start=1):
        suffix = "" if idx == 1 else f"page/{idx}/"
        url = f"/projects/{suffix}"
        html = page_html("list.html", {
            "page": "projects",
            "title": f"项目 · {cfg['name']}",
            "description": "我做过的一些项目与工具。",
            "canonical": _url(cfg, url),
            "heading": "项目",
            "subheading": "从零做出来的东西，每个都附上复盘与源码。",
            "items": chunk,
            "item_kind": "project",
            "base_url": "/projects/",
            "pagination": {
                "prev": f"/projects/page/{idx - 1}/" if idx > 1 else "",
                "next": f"/projects/page/{idx + 1}/" if idx < len(chunks) else "",
                "current": idx,
                "total": len(chunks),
            },
            "all_tags": tag_map,
        })
        _write(out / "projects" / suffix / "index.html", html)
        written.append(url)

    # --- 标签页 ---
    for tag, items in tag_map.items():
        slug = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", tag).strip("-").lower() or "tag"
        url = f"/tags/{slug}/"
        html = page_html("list.html", {
            "page": "tags",
            "title": f"#{tag} · {cfg['name']}",
            "description": f"标签 {tag} 下的全部内容。",
            "canonical": _url(cfg, url),
            "heading": f"#{tag}",
            "subheading": f"共 {len(items)} 条内容。",
            "items": items,
            "item_kind": "mixed",
            "base_url": url,
            "pagination": {"prev": "", "next": "", "current": 1, "total": 1},
            "all_tags": tag_map,
        })
        _write(out / "tags" / slug / "index.html", html)
        written.append(url)

    # --- 文章详情 ---
    for post in posts:
        body_html, toc = md.render(post["body"])
        idx = posts.index(post)
        prev_post = posts[idx + 1] if idx + 1 < len(posts) else None
        next_post = posts[idx - 1] if idx > 0 else None
        url = f"/posts/{post['slug']}/"
        html = page_html("post.html", {
            "page": "post",
            "title": f"{post['title']} · {cfg['name']}",
            "description": post["summary"] or cfg.get("description", ""),
            "canonical": _url(cfg, url),
            "og_type": "article",
            "post": post,
            "body": body_html,
            "toc": toc,
            "reading_time": md.reading_time(post["body"]),
            "prev_post": prev_post,
            "next_post": next_post,
        })
        _write(out / "posts" / post["slug"] / "index.html", html)
        written.append(url)

    # --- 项目详情 ---
    for project in projects:
        body_html, toc = md.render(project["body"])
        url = f"/projects/{project['slug']}/"
        html = page_html("project.html", {
            "page": "project",
            "title": f"{project['title']} · {cfg['name']}",
            "description": project["summary"] or cfg.get("description", ""),
            "canonical": _url(cfg, url),
            "og_type": "article",
            "project": project,
            "body": body_html,
            "toc": toc,
        })
        _write(out / "projects" / project["slug"] / "index.html", html)
        written.append(url)

    # --- 独立页面 ---
    for page in pages:
        body_html, toc = md.render(page["body"])
        url = f"/{page['slug']}/"
        html = page_html("page.html", {
            "page": page["slug"],
            "title": f"{page['title']} · {cfg['name']}",
            "description": page["summary"] or cfg.get("description", ""),
            "canonical": _url(cfg, url),
            "doc": page,
            "body": body_html,
            "toc": toc,
        })
        _write(out / page["slug"] / "index.html", html)
        written.append(url)

    # --- 404 ---
    html = page_html("404.html", {
        "page": "404",
        "title": f"404 · {cfg['name']}",
        "canonical": _url(cfg, "/404.html"),
    })
    _write(out / "404.html", html)

    # --- RSS ---
    rss = _build_rss(cfg, posts)
    _write(out / "rss.xml", rss)

    # --- sitemap ---
    _write(out / "sitemap.xml", _build_sitemap(cfg, written))

    # --- robots ---
    robots = "User-agent: *\nAllow: /\n"
    if cfg.get("url"):
        robots += f"\nSitemap: {_url(cfg, '/sitemap.xml')}\n"
    _write(out / "robots.txt", robots)

    # --- 搜索索引 ---
    _write(out / "search-index.json", _build_search_index(posts, projects, pages))

    # --- 静态资源 ---
    if STATIC.exists():
        for src in STATIC.rglob("*"):
            if src.is_dir():
                continue
            rel = src.relative_to(STATIC)
            dest = out / "assets" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

    return out


def _build_rss(cfg: Dict[str, Any], posts: List[Dict[str, Any]]) -> str:
    items = []
    for post in posts[:30]:
        url = _url(cfg, f"/posts/{post['slug']}/")
        pub = ""
        if post["date"]:
            dt = _dt.datetime.combine(post["date"], _dt.time(9, 0, 0))
            pub = format_datetime(dt)
        cats = "".join(f"<category>{c}</category>" for c in post["tags"])
        desc = post["summary"] or ""
        items.append(
            "<item>"
            f"<title>{_xml(post['title'])}</title>"
            f"<link>{url}</link>"
            f"<guid isPermaLink=\"true\">{url}</guid>"
            f"{cats}"
            f"<pubDate>{pub}</pubDate>"
            f"<description>{_xml(desc)}</description>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">'
        "<channel>"
        f"<title>{_xml(cfg['name'])}</title>"
        f"<link>{_url(cfg, '/')}</link>"
        f"<description>{_xml(cfg.get('description', ''))}</description>"
        f"<language>{_xml(cfg.get('lang', 'zh-CN'))}</language>"
        f"<atom:link href=\"{_url(cfg, '/rss.xml')}\" rel=\"self\" type=\"application/rss+xml\"/>"
        + "".join(items)
        + "</channel></rss>"
    )


def _xml(text: str) -> str:
    import html as _html

    return _html.escape(str(text), quote=False)


def _build_sitemap(cfg: Dict[str, Any], urls: List[str]) -> str:
    base = (cfg.get("url") or "").rstrip("/")
    entries = []
    for u in urls:
        loc = f"{base}{u}" if base else u
        entries.append(f"<url><loc>{loc}</loc></url>")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(entries)
        + "</urlset>"
    )


def _build_search_index(posts: List[Dict[str, Any]], projects: List[Dict[str, Any]], pages: List[Dict[str, Any]]) -> str:
    data = []
    for item in posts:
        data.append({
            "type": "post",
            "title": item["title"],
            "url": f"/posts/{item['slug']}/",
            "summary": item["summary"],
            "tags": [str(t) for t in item["tags"]],
            "date": item["date_str"],
        })
    for item in projects:
        data.append({
            "type": "project",
            "title": item["title"],
            "url": f"/projects/{item['slug']}/",
            "summary": item["summary"],
            "tags": [str(t) for t in item["tags"]],
            "date": item["date_str"],
        })
    for item in pages:
        data.append({
            "type": "page",
            "title": item["title"],
            "url": f"/{item['slug']}/",
            "summary": item["summary"],
            "tags": [],
            "date": item["date_str"],
        })
    return json.dumps(data, ensure_ascii=False, indent=2)