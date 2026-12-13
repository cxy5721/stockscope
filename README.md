# StockScope · A 股公告与行情

[打开交互式行情看板 · 贵州茅台](https://stockscope-frontend-3luu.onrender.com/?view=quotes&code=600519)　|　[平安银行](https://stockscope-frontend-3luu.onrender.com/?view=quotes&code=000001)　|　[公告归档](https://stockscope-frontend-3luu.onrender.com/)

## 线上地址

- 前端：https://stockscope-frontend-3luu.onrender.com
- 后端 API：https://stockscope-api-xky3.onrender.com （健康检查 `/health`）
- 代码仓库：https://github.com/cxy5721/stockscope

## A 股交互式行情看板

在「行情」输入六位股票代码，默认展示贵州茅台近六个月的日 K。切换分时、日 K、周 K、月 K，点击时间范围可还原视图。鼠标滚轮缩放，拖动平移，十字线联动价格、成交量及 MACD。点击「告」查看已归档公告摘要与原始 PDF，非交易日公告落在下一根可用的 K 线上。相邻标记在缩小时合并，详情保留每条公告的披露日。未归档的股票可从「公告」页抓取后返回。

`GET /api/market/600519?period=day` 支持 `day`、`week`、`month`、`minute`，返回 `bars`、来源、抓取时间与缓存状态。日线优先使用 [AKShare](https://akshare.akfamily.xyz/data/stock/stock.html) 的腾讯证券接口，按不复权价格计算，周月线按首开、末收、最高、最低、成交量求和聚合。分时使用新浪财经最近一个交易日的一分钟价格与成交量。日线备用源为新浪财经，分时备用源为腾讯证券。价格单位为元，成交量为股，时间均为北京时间。腾讯日线按手换算，可能与分钟加总略有差异。顶部显示最新交易日行情，图表下方分别列出行情截止时间和抓取时间。

日线与分时按股票分别缓存 180 秒与 60 秒。刷新会重新请求后端，并在缓存到期后更新上游数据。上游有延迟，不保证逐笔实时。双源失败时仅使用带时间标记的同股真实缓存，进程重启后缓存失效，无可用行情时返回错误。

FastAPI 在截取显示区间前计算指标，窗口不足时均线及布林带保留空值。分时图按当日分钟序列计算。

- MA 为最近 5、10、20 根收盘价的算术平均值。
- BOLL 中轨为 MA20，上下轨为中轨加减两倍总体标准差。两组主图指标可分别开关。
- MACD 副图中 DIF 为 EMA12 减 EMA26，DEA 为 DIF 的 EMA9，柱值为 2 × (DIF − DEA)。快慢均线以首个收盘价初始化。
- 日成交量达到前 20 个交易日平均值的两倍时显示菱形，不将当日计入基准。

在 `backend` 运行 `python -m unittest -v test_market`，检查指标、时间聚合、分时去重、代码校验与故障回退。

## A 股场外信息接入与清洗

首页输入 `600519`、`SH600519`、`600519.SH`、`贵州茅台` 或 `回购`，点击「立即抓取」。FastAPI 使用巨潮资讯的股票目录及公告检索接口定位 PDF，每次最多采集 12 篇。页面显示披露时间、来源、清洗后的摘要和原文 PDF 链接，阅读区可切换清洗后、原始文本与并排对照。相关性排序优先展示标题以检索词开头的公告，随后比较命中次数，最后按披露时间排序。

数据库同时保存 PDF 的原始提取文本和清洗后正文。清洗压缩多余空白，移除页码、重复页眉页脚和独立的转载声明，并合并明显断开的正文行。去重先匹配来源公告 ID，再用规范化股票代码、标题及披露日生成 SHA-256 唯一键。旧版公告迁移时保留原 ID。抓取失败和跳过重复分开统计，来源只给日期时页面显示日期。

### 三个检查点

以下命令在安装后端依赖后于 `backend/` 执行。

```bash
python adapter.py 600519 --snapshot /tmp/stockscope-sample-raw.json
export DISCLOSURE_DB="$(mktemp -d)/disclosures.sqlite3"
export DISCLOSURE_SEED=0
python ingest.py SH600519
python ingest.py 600519.SH
```

- CP1 实测 12 条，终端输出每条的标题、披露时间、PDF 链接和完整原始文本。可将终端输出重定向到文件，也可通过 `--snapshot` 保存 JSON 快照。
- CP2 以空 SQLite 库实测，第一次新增 12 条，第二次新增 0 条、跳过 12 条，归档总数为 12 条。使用不同公告 ID 插入同标题、同日、同证券的记录也会被唯一索引拦截。
- CP3 可从前端点「立即抓取」，在同一页查询、切换或对照正文。提交图选用贵州茅台的中期利润分配公告，并展示第二次抓取的去重数字。[课程提交截图](evidence/2024212943_陈馨宜_600519_demo.png)

本地默认使用 `backend/var/disclosures.sqlite3`。可用 `DISCLOSURE_DB` 更改文件位置，用 `DISCLOSURE_DATABASE_URL` 接入 PostgreSQL。Render Blueprint 提供免费 Postgres 绑定，已有独立服务需在后端配置数据库变量。免费 Web Service 上的本地 SQLite 会随实例休眠或重新部署而丢失，免费 Postgres 的使用期为 30 天。

默认初次建库导入上轮留存的 12 条真实公告。可用 `DISCLOSURE_SEED=0` 从空库验收。遇到数据源超时，已归档公告仍可读取。扫描件、超过 10 MB 或 160 页的 PDF 会计入提取失败。

| 接口 | 用途 |
| --- | --- |
| `POST /api/intel/fetch` | 传入 JSON `{"query":"600519"}` 触发抓取。返回抓回、新增、重复和正文提取失败的篇数。 |
| `GET /api/intel?query=600519&source=all&sort=time` | 读取已入库公告，支持 `sort=relevance`。前端使用 `include_text=false` 先读摘要。 |
| `GET /api/disclosures/{id}` | 按公告 ID 读取完整原始文本和清洗后正文。 |

适配器、存储字段及阅读区交互参考了 [JuFlow](https://github.com/rockbenben/juflow) 的设计。正文用 React 文本节点渲染。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 18 + Vite 5 + Apache ECharts 6（暗黑金融风，遵循 Google Modern Web Guidance） |
| 后端 | FastAPI + Uvicorn + AKShare |
| 部署 | Render（后端 Web Service + 前端静态站点，均免费） |

## 旧版快照接口

首轮作业的 `/api/stock/{code}` 和 `?code=AAPL` 仍保留演示模式，可返回标明来源的 Mock 快照。`DATA_SOURCE` 仅影响该旧版接口。A 股看板只从 `/api/market` 读取真实数据。

## 本地启动

### 1. 后端（端口 8000）

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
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
│   │   ├── market.py   # 真实行情与量化指标
│   │   ├── data.py     # 旧版快照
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
