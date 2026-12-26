---
title: 这个站点怎么做的
summary: 一套零依赖的 Markdown + Python 静态站，以及为什么我不用现成的博客框架。
order: 20
nav: false
---

## 一句话

Markdown 写内容，Python 标准库构建，输出纯静态 HTML。没有数据库，没有前端框架，没有构建产物依赖。

## 为什么不用现成的博客框架

不是框架不好，是**内容的所有权**问题：

- 内容是 `.md` 文件，存在 Git 里，改一个字就是一次 commit
- 构建产物是纯静态 HTML，放 GitHub Pages / Cloudflare Pages / 自己的服务器都行
- 换一个主题只需要改 `static/css/site.css`
- 十年后打开依然能读懂今天写了什么

## 目录结构

```text
content/          ← 你写内容的唯一入口
  site.json       ← 站点信息、社交链接
  pages/          ← 独立页面（关于我、说明等）
  projects/       ← 项目
  posts/          ← 文章
templates/        ← 页面骨架
static/           ← CSS / JS / 图片
sitekit/          ← 构建器（纯 Python 标准库）
build.py          ← 命令行入口
```

## 构建

```bash
python build.py            # 构建到 dist/
python build.py --serve    # 构建并在本地预览
python build.py --check    # 只校验内容格式
```

## 写作流程

1. 新建一个 `.md` 文件，加上 front matter
2. `python build.py --serve` 本地预览
3. 提交到 Git，推送触发自动部署
4. 同步分发到各个社媒平台

front matter 的字段说明见仓库根目录的 `README.md`。