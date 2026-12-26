# 个人品牌站点 + 内容系统

一个**零依赖**的个人品牌站：Markdown 写内容，Python 标准库构建，输出纯静态 HTML。
站点同时是你的**内容源**——文章首发在这里，再一键分发到各个社媒平台。

```
content/  →  Markdown（你唯一需要动的地方）
   ↓
build.py  →  Python 构建（无第三方依赖）
   ↓
dist/     →  纯静态 HTML（放哪都能跑）
```

## 快速开始

```bash
# 1. 改站点信息
#    编辑 content/site.json —— 名字、简介、社交链接

# 2. 写内容
#    content/posts/    文章
#    content/projects/ 项目
#    content/pages/    独立页面（关于我等）

# 3. 构建 + 本地预览
python build.py --serve
#    → http://127.0.0.1:8000/
```

其他命令：

```bash
python build.py            # 构建到 dist/
python build.py --drafts   # 连草稿一起构建
python build.py --check    # 只校验内容格式，不产出文件
python build.py --out public
```

> **零依赖**：只用 Python 标准库。如果你环境里恰好装了 `markdown-it-py` 和 `PyYAML`，会自动用上（渲染质量更好）；没有也能正常构建。

## 目录结构

```text
个人项目/
├─ build.py              命令行入口
├─ sitekit/              构建器（纯标准库）
│  ├─ md.py              Markdown 渲染（含零依赖回退实现）
│  ├─ tmpl.py            迷你模板引擎
│  ├─ frontmatter.py     front matter 解析
│  └─ site.py            构建管线
├─ content/              ← 你写内容的地方
│  ├─ site.json          站点信息、社交链接
│  ├─ pages/             独立页面
│  ├─ projects/          项目
│  └─ posts/             文章
├─ templates/            页面骨架（base / index / list / post / project / page / 404）
├─ static/               CSS / JS / 图片
│  ├─ css/site.css       全站样式（深浅色双主题）
│  ├─ js/site.js         主题切换、代码复制、目录高亮
│  └─ img/
├─ scripts/
│  ├─ newpost.py         新建文章/项目骨架
│  └─ distribute.py      一稿多发：生成各平台发布文案
├─ docs/                 ← 运营策略文档，先读这里
│  ├─ 01-定位与平台策略.md
│  ├─ 02-内容节奏与选题库.md
│  └─ 03-发布流程.md
└─ dist/                 构建产物（不提交 Git）
```

## 内容格式

每个 `.md` 文件顶部是 front matter：

```yaml
---
title: 文章标题
date: 2026-01-08
summary: 一句话摘要，用于列表页和 SEO
tags: [独立开发, 复盘]
---
```

### 文章 `content/posts/*.md`

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `title` | ✅ | 标题 |
| `date` | ✅ | 日期，决定排序 |
| `summary` | ✅ | 列表页和搜索结果里的摘要 |
| `tags` | | 标签，自动生成 `/tags/<标签>/` 页面 |
| `draft` | | `true` 则不出现在正式站点（`--drafts` 才可见） |

### 项目 `content/projects/*.md`

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `title` | ✅ | 项目名 |
| `date` | | 日期 |
| `summary` | ✅ | 一句话说明 |
| `status` | | `已发布` / `进行中` / `归档`，显示成小徽章 |
| `stack` | | 技术栈标签，如 `[Python, SQLite]` |
| `featured` | | `true` 才会进首页「精选项目」 |
| `order` | | 排序权重，小的靠前 |
| `links` | | `github` / `demo` / `blog` |

### 独立页面 `content/pages/*.md`

文件名即 URL（`about.md` → `/about/`）。`nav: false` 表示不显示在顶部导航。

## 部署

产物在 `dist/`，纯静态，任选其一：

**GitHub Pages**

```yaml
# .github/workflows/deploy.yml
name: deploy
on:
  push: { branches: [main] }
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: python build.py
      - uses: actions/upload-pages-artifact@v3
        with: { path: './dist' }
      - uses: actions/deploy-pages@v4
        id: deploy
  # ...
```

**Cloudflare Pages / Vercel / Netlify**：构建命令填 `python build.py`，输出目录填 `dist`。

**自建服务器**：`scp -r dist/* user@host:/var/www/personal/`。

部署完记得把 `content/site.json` 里的 `url` 填成真实域名——sitemap 和 RSS 会用到它。

## 写作工作流

```bash
# 新建一篇草稿
python scripts/newpost.py post "标题" --tags 独立开发,复盘

# 写完构建、校验
python build.py --check
python build.py --serve

# 生成各平台的发布文案
python scripts/distribute.py content/posts/你的文章.md
```

## 换主题

改 `static/css/site.css` 就行，变量都集中在 `:root` 和 `[data-theme="dark"]` 两处。
页面结构改 `templates/`，模板语法见 `sitekit/tmpl.py` 顶部注释。

## 许可

代码可自由使用。内容版权归你自己。