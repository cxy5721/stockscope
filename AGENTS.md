# StockScope Agent Instructions

本项目为前后端分离的股票行情查询演示。Baseline 目标：**Baseline Widely available**。

## 浏览器支持策略

- 目标 **Baseline Widely available**：默认使用广泛支持的现代 Web 能力，必要时按指南提供回退。
- 明暗主题默认深色（暗黑金融风），同时支持浅色，通过 `data-theme` + `color-scheme` 切换。

## 写前端代码前

- 使用已安装的 Google **Modern Web Guidance**（`.agents/skills/modern-web-guidance`）检索相关模式，再写 HTML/CSS/客户端 JS。
- 保持 UI 简洁：**去掉不必要的次级标签与说明，让布局本身说明一切**。
- 颜色不单独表意（涨跌同时用箭头 + 正负号 + 颜色）。
- 表单用语义元素（`<search>`/`<form>`/`<label>`），校验用 `:user-invalid` + `aria-invalid`，异步结果用 `aria-live` 播报。
- 焦点可见、触控目标 ≥ 48px、尊重 `prefers-reduced-motion`。

## 写后端代码前

- 数据适配层 `backend/app/data.py`：Mock 为主，akshare 可选，失败回退 Mock。
