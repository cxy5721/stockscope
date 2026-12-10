# StockScope · A 股公告与行情

首页按股票代码、公司简称或标题关键词检索 A 股公告。行情查询由顶部「行情」进入，原有 `?code=AAPL` 链接仍可直达。

## 线上地址

- 前端：https://stockscope-frontend-3luu.onrender.com
- 后端 API：https://stockscope-api-xky3.onrender.com （健康检查 `/health`）
- 代码仓库：https://github.com/cxy5721/stockscope

## 公告采集与验收

浏览器输入 `600519`、`贵州茅台` 或 `回购`。FastAPI 用巨潮资讯 A 股代码表识别代码及简称，通过历史公告检索接口获取最新匹配项，每次最多采集六篇。后端从官方静态站点下载 PDF，保存公告 ID、股票、标题、披露日期、采集时间、来源链接、页数、原始文本和清洗后正文。同一公告以来源 ID 去重；数据库的唯一键也约束并发写入。详情支持清洗后正文、原始文本和并排对照。

本地默认写入 `backend/var/disclosures.sqlite3`，可用 `DISCLOSURE_DB` 更改文件位置。设置 `DISCLOSURE_DATABASE_URL` 可改用 PostgreSQL。Render Blueprint 提供免费 Postgres 绑定；单独创建的服务需在后端环境变量中绑定数据库。免费 Web Service 的本地 SQLite 可能随实例休眠或重新部署而丢失，免费 Postgres 的使用期为 30 天。

首次启动会导入仓库内十二份实际采集的公告，可沿原始 PDF 链接核对。每次检索都会查询上游，若上游不可达，页面明确提示使用本地归档。扫描件、超过 10 MB 或 160 页的 PDF 会跳过并计数。

- [贵州茅台公告列表与正文](evidence/600519-results.png)
- [同一公告的原始与清洗后文本](evidence/600519-text-comparison.png)
- 检索接口为 `GET /api/disclosures?q=600519`，全文接口为 `GET /api/disclosures/{公告ID}`。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 18 + Vite 5（暗黑金融风，遵循 Google Modern Web Guidance） |
| 后端 | FastAPI + Uvicorn（数据适配层：Mock 为主 + 可选 akshare 真实行情） |
| 部署 | Render（后端 Web Service + 前端静态站点，均免费） |

## 数据方案

后端 `backend/app/data.py` 实现「数据适配层」：

- **Mock（默认）**：内置 AAPL / TSLA / NVDA / MSFT / 600519 / 000001 / 300750 等演示标的；未知代码按哈希生成确定性行情，保证任意输入都能返回数据。
- **真实行情（可选）**：`pip install akshare` 后，`DATA_SOURCE=auto`（默认）会优先尝试 akshare 拉取实时行情，失败自动回退 Mock；`DATA_SOURCE=real` 不回退；`DATA_SOURCE=mock` 恒用 Mock。

## 本地启动

### 1. 后端（端口 8000）

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # 可选：pip install akshare 启用真实行情
uvicorn app.main:app --reload --port 8000
```

健康检查：`http://localhost:8000/health`

### 2. 前端（端口 5173）

```bash
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173`，Vite 会把 `/api` 请求代理到本地 FastAPI。

## 部署

仓库根目录的 [`render.yaml`](render.yaml) 是 Render Blueprint，同时定义后端与前端两个服务；在 Render 控制台 **New → Blueprint** 选择本仓库即可一键部署。

### 后端 → Render Web Service

- 根目录 `backend`，运行时 Python，启动命令 `uvicorn app.main:app --host 0.0.0.0 --port $PORT`。
- 环境变量：`DATA_SOURCE` = `auto` / `mock` / `real`；`FRONTEND_ORIGINS`（可选，留空则默认允许所有来源跨域）。

### 前端 → Render 静态站点

- 根目录 `frontend`，构建命令 `npm ci && npm run build`，发布目录 `dist`。
- 环境变量：`VITE_API_BASE_URL` = 后端地址（如 `https://stockscope-api-xky3.onrender.com`）。

> 免费额度：Render 静态站点免费；Render 免费 Web Service 每月 750 小时，但 15 分钟无流量会休眠、首次访问冷启动约 30s–1min。

## Modern Web Guidance

项目已安装 Google Chrome 团队的 [Modern Web Guidance](https://developer.chrome.com/docs/modern-web-guidance)，安装目录 `.agents/skills/modern-web-guidance`。前端实现遵循其中的表单语义、可访问性、颜色（不单独用颜色表意）、暗色主题、焦点反馈、响应式与去噪原则（参见 [AGENTS.md](AGENTS.md)）。

## 报告

[`report/main.tex`](report/main.tex) 沿用北邮《自然语言处理》实践报告模板，使用 XeLaTeX 编译，一页纸，含「引言 / 方法 / 实验 / 结论」四部分。

## 目录结构

```
stock-scope/
├── backend/            # FastAPI 后端
│   ├── app/
│   │   ├── main.py     # 路由 + CORS
│   │   ├── data.py     # Mock + akshare 数据适配层
│   │   └── models.py   # Pydantic 模型
│   └── requirements.txt
├── frontend/           # React + Vite 前端
│   ├── src/
│   │   ├── App.jsx     # 主组件
│   │   ├── styles.css  # 主题与样式
│   │   └── ...
│   └── package.json
├── report/             # 一页 XeLaTeX 报告
└── render.yaml         # Render Blueprint
```
