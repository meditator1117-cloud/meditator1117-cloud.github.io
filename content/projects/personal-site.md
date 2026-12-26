---
title: Personal Site
date: 2026-02-10
summary: Markdown 写内容，Python 标准库构建，输出纯静态 HTML。自己的内容源，不依赖任何平台算法。
tags: [工具, Python, 静态站]
status: 已发布
featured: true
order: 2
stack: [Python, Markdown, GitHub Actions]
links:
  github: https://github.com/meditator1117-cloud/meditator1117-cloud.github.io
---

## 为什么做这个

做个人品牌，最怕的不是没人看，是**内容不在自己手里**。

平台账号一封、内容一删、算法一改，几年的积累就没了。所以我给自己的规则是：**文章首发在自有站点，其他平台都是分发渠道。**

这个站点就是那个自有站点。

## 零依赖

整个站点只用 Python 标准库：

```text
content/     ← Markdown，你唯一需要动的地方
   ↓
build.py    ← Python 构建器，无第三方依赖
   ↓
dist/       ← 纯静态 HTML，放哪都能跑
```

连 Markdown 渲染都有零依赖回退实现：环境里恰好装了 `markdown-it-py` 和 `PyYAML` 就用上（渲染质量更好），没有也能正常构建。

## 内容即源码

每个 `.md` 文件顶部是 front matter：

```yaml
---
title: 文章标题
date: 2026-01-08
summary: 一句话摘要，用于列表页和 SEO
tags: [独立开发, 复盘]
---
```

改一个字就是一次 commit。十年后打开，依然能读懂今天写了什么。

## 一次写，多处发

`scripts/distribute.py` 负责一稿多发：根据同一份 Markdown 生成不同平台的发布文案（标题长度、话题标签、正文长度都按平台调过）。

配合 GitHub Actions，push 之后自动构建并部署到 GitHub Pages，构建前还会跑 `--check` 校验 front matter，内容写坏了不会上线。

## 特点

- 纯静态，无数据库、无前端框架
- RSS / sitemap / 标签页 / 搜索索引 / 深浅双主题
- 一条命令本地预览：`python build.py --serve`
- 换主题只改 `static/css/site.css` 里的变量

这个站点本身的代码就在 [GitHub 仓库](https://github.com/meditator1117-cloud/meditator1117-cloud.github.io) 里。
