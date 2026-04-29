# Python Hot Monitor

这个目录是将 `yupi-hot-monitor-master` 改写后的 **纯 Python 版本**（不依赖 Node.js / TypeScript）。

## 技术栈

- FastAPI（后端 API）
- SQLAlchemy + SQLite（数据持久化）
- APScheduler（定时热点检查）
- requests + BeautifulSoup（网页抓取）
- python-socketio（实时推送）
- Streamlit（Python 前端界面）

## 功能覆盖

- 关键词管理（增删改查 / 启停）
- 热点聚合与筛选（Bing、HackerNews、Bilibili、微博热搜）
- AI 相关性分析（OpenRouter，可选）
- 通知管理（未读计数、已读、清空）
- 设置管理（key-value）
- 定时任务（默认每 30 分钟执行一次检查）

> 说明：Twitter 搜索与邮件通知为可选能力，需要配置 `.env`。

## 快速启动

1. 创建并激活虚拟环境

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate
```

2. 安装依赖

```bash
pip install -r requirements.txt
```

3. 配置环境变量

```bash
cp .env.example .env
```

4. 启动 API 服务

```bash
uvicorn main:app --reload --port 3001
```

5. 启动 Web 前端（推荐，接近原项目交互）

```bash
uvicorn web_frontend:app --reload --port 5173
```

6. 启动 Streamlit 前端（可选）

```bash
streamlit run dashboard.py
```

## 测试

```bash
pytest -q
```

## 主要 API

- `GET /api/health`
- `GET/POST/PUT/DELETE /api/keywords`
- `PATCH /api/keywords/{id}/toggle`
- `GET /api/hotspots`
- `GET /api/hotspots/stats`
- `POST /api/hotspots/search`
- `POST /api/check-hotspots`
- `GET/PUT /api/settings`
- `GET /api/notifications`
- `PATCH /api/notifications/{id}/read`
- `PATCH /api/notifications/read-all`
- `DELETE /api/notifications/{id}`
- `DELETE /api/notifications`

## 目录说明

- `main.py`: FastAPI 应用、模型、路由、定时任务、抓取与 AI 分析
- `dashboard.py`: Streamlit 前端页面
