# 部署指南

两种方式：**A. 给助手提供凭据代跑**（最省事），**B. 手动点几下完成**。二者产物一致。

## 前置：把代码放到 GitHub

方式 A（直接推送）：

```bash
cd stock-scope
git remote add origin https://github.com/<你的用户名>/stockscope.git
git branch -M main
git push -u origin main
```

方式 B（从离线 bundle 恢复后再推送）：

```bash
git clone stockscope-repo.bundle stockscope
cd stockscope && git branch -M main
# 然后按方式 A 推送到你的 GitHub
```

> 仓库设为**公开**，评审老师才能打开「仓库链接」。

## 1. Render 部署后端

方式 A（Blueprint 一键）：

1. 打开 https://dashboard.render.com → **New → Blueprint**。
2. 选择 GitHub 仓库 `stockscope`，Render 自动读取根目录 `render.yaml` 并创建 `stockscope-api` 服务。
3. 部署完成后记下后端地址：`https://stockscope-api.onrender.com`。

方式 B（手动创建 Web Service）：

1. **New → Web Service** → 连接仓库。
2. Root Directory = `backend`；Runtime = Python 3。
3. Build Command = `pip install -r requirements.txt`。
4. Start Command = `uvicorn app.main:app --host 0.0.0.0 --port $PORT`。
5. 环境变量：`DATA_SOURCE` = `auto`（`FRONTEND_ORIGINS` 可留空）。
6. **Create Web Service**，等待部署完成。

验证：访问 `https://stockscope-api.onrender.com/health`，应返回 `{"status":"ok"}`。

## 2. Render 部署前端（静态站点）

方式 A（Blueprint）：仓库根目录 `render.yaml` 已同时定义后端与前端，Blueprint 会自动创建 `stockscope-frontend` 静态站点。

方式 B（手动创建 Static Site）：

1. **New → Static Site** → 连接仓库。
2. Root Directory = `frontend`；Build Command = `npm ci && npm run build`；Publish Directory = `dist`。
3. 环境变量 `VITE_API_BASE_URL` = 后端地址（如 `https://stockscope-api-xky3.onrender.com`）。
4. **Create Static Site**，记下前端地址 `https://<你的前端>.onrender.com`。

## 3. 验证

打开 `https://<你的前端>.onrender.com`，输入 `AAPL`，应看到 Apple Inc. 的行情；输入 `600519` 应看到贵州茅台。

## 免费额度提示

- Render 静态站点免费（CDN 加速，无冷启动）。
- Render 免费 Web Service 每月 750 小时，但 15 分钟无流量会休眠，首次访问冷启动约 30s–1min（耐心等首次加载即可）。
