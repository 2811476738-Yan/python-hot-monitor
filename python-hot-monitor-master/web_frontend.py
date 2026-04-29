import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse


BACKEND_ORIGIN = os.getenv("BACKEND_ORIGIN", "http://localhost:3001")

app = FastAPI(title="Python Hot Monitor Web")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return f"""
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Python Hot Monitor</title>
  <style>
    :root {{
      --bg: #f3f6fb;
      --panel: #ffffff;
      --line: #d8e0ef;
      --text: #1d2a44;
      --text-muted: #5f6d8a;
      --primary: #2f6fff;
      --primary-hover: #2458ca;
      --danger: #d84a58;
      --success: #12a150;
      --shadow: 0 8px 24px rgba(30, 72, 160, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
      background: var(--bg);
      color: var(--text);
    }}
    .container {{ max-width: 1200px; margin: 0 auto; padding: 24px; }}
    .header {{ margin-bottom: 18px; }}
    h1 {{ margin: 0 0 8px; font-size: 38px; letter-spacing: 0.5px; }}
    .small {{ color: var(--text-muted); font-size: 13px; }}
    .grid {{ display: grid; grid-template-columns: 1fr; gap: 16px; }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 16px;
      box-shadow: var(--shadow);
    }}
    .panel h2 {{ margin: 0 0 14px; font-size: 28px; }}
    .row {{ display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }}
    .field {{ flex: 1; min-width: 180px; }}
    input, select, button {{
      width: 100%;
      border: 1px solid #b8c5de;
      border-radius: 10px;
      padding: 11px 12px;
      font-size: 16px;
      background: #fff;
    }}
    input:focus, select:focus {{
      outline: 2px solid #9cb7ff;
      border-color: #7da0ff;
    }}
    button {{
      width: auto;
      cursor: pointer;
      background: #fff;
      color: var(--text);
      transition: .15s ease;
    }}
    button.primary {{
      background: var(--primary);
      color: #fff;
      border-color: var(--primary);
    }}
    button.primary:hover {{ background: var(--primary-hover); border-color: var(--primary-hover); }}
    button.danger {{ border-color: #f0b7be; color: var(--danger); }}
    button:disabled {{ opacity: .65; cursor: not-allowed; }}
    .list {{ display: flex; flex-direction: column; gap: 10px; }}
    .card {{
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 12px;
      background: #fff;
    }}
    .title {{ font-size: 17px; font-weight: 700; margin-bottom: 6px; }}
    .meta {{ color: var(--text-muted); font-size: 13px; line-height: 1.5; }}
    .toolbar {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }}
    .toolbar .field {{ min-width: 140px; }}
    .empty {{ color: var(--text-muted); padding: 8px 0; }}
    .status {{
      position: sticky;
      top: 12px;
      z-index: 5;
      margin-bottom: 12px;
      border-radius: 10px;
      padding: 10px 12px;
      border: 1px solid var(--line);
      background: #fff;
      display: none;
    }}
    .status.show {{ display: block; }}
    .status.ok {{ border-color: #a5dfbe; color: #0f7e3f; background: #edfbf3; }}
    .status.err {{ border-color: #f0c0c5; color: #9f2531; background: #fff2f4; }}
    .split {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
    @media (max-width: 900px) {{ .split {{ grid-template-columns: 1fr; }} h1 {{ font-size: 30px; }} }}
  </style>
</head>
<body>
  <div class="container">
    <div id="status" class="status"></div>
    <div class="header">
      <h1>AI 热点监控</h1>
      <p class="small">后端地址：{BACKEND_ORIGIN}</p>
    </div>

    <div class="grid">
      <section class="panel">
        <h2>关键词</h2>
        <div class="row">
          <input id="kwText" class="field" placeholder="输入关键词，例如：AI Agent" />
          <input id="kwCategory" class="field" placeholder="分类（可选）" />
          <button class="primary" onclick="addKeyword()">新增关键词</button>
          <button onclick="checkNow()">立即检查热点</button>
        </div>
        <div id="keywords" class="list"></div>
      </section>

      <section class="panel">
        <h2>手动查询</h2>
        <div class="row">
          <input id="manualQuery" class="field" placeholder="输入任意关键词进行即时查询" />
          <select id="manualSources" class="field" multiple size="5">
            <option value="twitter">twitter</option>
            <option value="bing" selected>bing</option>
            <option value="hackernews">hackernews</option>
            <option value="bilibili">bilibili</option>
            <option value="weibo">weibo</option>
          </select>
          <button class="primary" onclick="manualSearch()">立即查询</button>
        </div>
        <p class="small">提示：按住 Ctrl 可多选来源。</p>
        <div id="manualResults" class="list"></div>
      </section>

      <section class="panel">
        <h2>热点</h2>
        <div class="toolbar">
          <select id="source" class="field">
            <option value="">全部来源</option>
            <option value="twitter">twitter</option>
            <option value="bing">bing</option>
            <option value="hackernews">hackernews</option>
            <option value="bilibili">bilibili</option>
            <option value="weibo">weibo</option>
          </select>
          <select id="importance" class="field">
            <option value="">全部重要性</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="urgent">urgent</option>
          </select>
          <select id="sortBy" class="field">
            <option value="createdAt">createdAt</option>
            <option value="publishedAt">publishedAt</option>
            <option value="importance">importance</option>
            <option value="relevance">relevance</option>
            <option value="hot">hot</option>
          </select>
          <button onclick="loadHotspots()">刷新热点</button>
        </div>
        <div id="hotspots" class="list"></div>
      </section>

      <section class="panel">
        <h2>通知</h2>
        <div class="row">
          <button onclick="markReadAll()">全部标记已读</button>
          <button class="danger" onclick="clearNotifications()">清空通知</button>
        </div>
        <div id="notifications" class="list"></div>
      </section>
    </div>
  </div>

  <script src="https://cdn.socket.io/4.7.5/socket.io.min.js"></script>
  <script>
    const API = "{BACKEND_ORIGIN}/api";
    const socket = io("{BACKEND_ORIGIN}");
    const statusEl = document.getElementById("status");

    function showStatus(msg, type = "ok") {{
      statusEl.className = `status show ${'{'}type{'}'}`;
      statusEl.textContent = msg;
      setTimeout(() => {{
        statusEl.classList.remove("show");
      }}, 2800);
    }}

    socket.on("connect", () => console.log("socket connected", socket.id));
    socket.on("notification", (n) => {{
      const el = document.getElementById("notifications");
      const div = document.createElement("div");
      div.className = "card";
      div.innerText = `[实时通知] ${'{'}n.title{'}'} - ${'{'}n.content{'}'}`;
      el.prepend(div);
      showStatus("收到实时通知");
    }});
    socket.on("hotspot:new", (h) => {{
      const el = document.getElementById("hotspots");
      const div = document.createElement("div");
      div.className = "card";
      div.innerHTML = `<div class="title">${'{'}h.title{'}'}</div><div class="meta">${'{'}h.source{'}'} / ${'{'}h.importance{'}'} / relevance ${'{'}h.relevance{'}'}</div>`;
      el.prepend(div);
      showStatus("发现新热点");
    }});

    async function j(url, opt) {{
      const r = await fetch(url, opt);
      if (!r.ok) {{
        const t = await r.text();
        throw new Error(t || "request failed");
      }}
      return r.status === 204 ? null : r.json();
    }}

    async function addKeyword() {{
      try {{
        const text = document.getElementById("kwText").value.trim();
        const category = document.getElementById("kwCategory").value.trim();
        if (!text) return showStatus("请先输入关键词", "err");
        await j(`${'{'}API{'}'}/keywords`, {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ text, category: category || null }})
        }});
        document.getElementById("kwText").value = "";
        showStatus("关键词新增成功");
        await loadKeywords();
      }} catch (e) {{
        showStatus(`新增失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    async function toggleKeyword(id) {{
      try {{
        await j(`${'{'}API{'}'}/keywords/${'{'}id{'}'}/toggle`, {{ method: "PATCH" }});
        await loadKeywords();
      }} catch (e) {{
        showStatus(`切换失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    async function checkNow() {{
      try {{
        const data = await j(`${'{'}API{'}'}/check-hotspots`, {{ method: "POST" }});
        showStatus(`检查完成，新发现 ${'{'}data.newHotspots || 0{'}'} 条`);
        await Promise.all([loadHotspots(), loadNotifications()]);
      }} catch (e) {{
        showStatus(`检查失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    async function loadKeywords() {{
      const el = document.getElementById("keywords");
      try {{
        const data = await j(`${'{'}API{'}'}/keywords`);
        el.innerHTML = "";
        const active = [];
        if (!data.length) {{
          el.innerHTML = '<div class="empty">还没有关键词，先添加一个开始监控。</div>';
          return;
        }}
        data.forEach(k => {{
          if (k.isActive) active.push(k.text);
          const div = document.createElement("div");
          div.className = "card";
          div.innerHTML = `<div class="title">${'{'}k.text{'}'}</div>
            <div class="meta">分类：${'{'}k.category || "未分类"{'}'} | 热点数：${'{'}k._count.hotspots{'}'} | 状态：${'{'}k.isActive ? "启用" : "停用"{'}'}</div>
            <div style="margin-top:8px;"><button onclick="toggleKeyword('${'{'}k.id{'}'}')">切换启用</button></div>`;
          el.appendChild(div);
        }});
        socket.emit("subscribe", active);
      }} catch (e) {{
        el.innerHTML = `<div class="empty">关键词加载失败：${'{'}e.message{'}'}</div>`;
      }}
    }}

    async function loadHotspots() {{
      const el = document.getElementById("hotspots");
      try {{
        const source = document.getElementById("source").value;
        const importance = document.getElementById("importance").value;
        const sortBy = document.getElementById("sortBy").value;
        const params = new URLSearchParams({{ page: "1", limit: "50", sortBy, sortOrder: "desc" }});
        if (source) params.set("source", source);
        if (importance) params.set("importance", importance);
        const data = await j(`${'{'}API{'}'}/hotspots?${'{'}params.toString(){'}'}`);
        el.innerHTML = "";
        if (!data.data.length) {{
          el.innerHTML = '<div class="empty">暂无热点数据。</div>';
          return;
        }}
        data.data.forEach(h => {{
          const div = document.createElement("div");
          div.className = "card";
          div.innerHTML = `<div class="title">${'{'}h.title{'}'}</div>
            <div class='meta'>来源：${'{'}h.source{'}'} | 重要性：${'{'}h.importance{'}'} | 相关性：${'{'}h.relevance{'}'}</div>
            <div style="margin-top:6px;"><a href="${'{'}h.url{'}'}" target="_blank">查看原文</a></div>`;
          el.appendChild(div);
        }});
      }} catch (e) {{
        el.innerHTML = `<div class="empty">热点加载失败：${'{'}e.message{'}'}</div>`;
      }}
    }}

    async function loadNotifications() {{
      const el = document.getElementById("notifications");
      try {{
        const data = await j(`${'{'}API{'}'}/notifications?page=1&limit=50`);
        el.innerHTML = "";
        if (!data.data.length) {{
          el.innerHTML = '<div class="empty">暂无通知。</div>';
          return;
        }}
        data.data.forEach(n => {{
          const div = document.createElement("div");
          div.className = "card";
          div.innerText = `[${'{'}n.isRead ? "已读" : "未读"{'}'}] ${'{'}n.title{'}'} - ${'{'}n.content{'}'}`;
          el.appendChild(div);
        }});
      }} catch (e) {{
        el.innerHTML = `<div class="empty">通知加载失败：${'{'}e.message{'}'}</div>`;
      }}
    }}

    async function markReadAll() {{
      try {{
        await j(`${'{'}API{'}'}/notifications/read-all`, {{ method: "PATCH" }});
        showStatus("已全部标记为已读");
        await loadNotifications();
      }} catch (e) {{
        showStatus(`操作失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    async function clearNotifications() {{
      try {{
        await j(`${'{'}API{'}'}/notifications`, {{ method: "DELETE" }});
        showStatus("通知已清空");
        await loadNotifications();
      }} catch (e) {{
        showStatus(`清空失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    function getManualSources() {{
      const select = document.getElementById("manualSources");
      return Array.from(select.options).filter(x => x.selected).map(x => x.value);
    }}

    async function manualSearch() {{
      const query = document.getElementById("manualQuery").value.trim();
      const el = document.getElementById("manualResults");
      if (!query) return showStatus("请先输入查询关键词", "err");
      try {{
        el.innerHTML = '<div class="empty">查询中...</div>';
        const payload = {{ query, sources: getManualSources() }};
        const data = await j(`${'{'}API{'}'}/hotspots/search`, {{
          method: "POST",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify(payload),
        }});
        el.innerHTML = "";
        if (!data.results || !data.results.length) {{
          el.innerHTML = '<div class="empty">暂无查询结果。</div>';
          return;
        }}
        data.results.forEach(r => {{
          const div = document.createElement("div");
          div.className = "card";
          const analysis = r.analysis || {{}};
          div.innerHTML = `<div class="title">${'{'}r.title || "(无标题)"{'}'}</div>
            <div class="meta">来源：${'{'}r.source{'}'} | 相关性：${'{'}analysis.relevance ?? "N/A"{'}'} | 重要性：${'{'}analysis.importance ?? "N/A"{'}'}</div>
            <div style="margin-top:6px;"><a href="${'{'}r.url{'}'}" target="_blank">查看原文</a></div>`;
          el.appendChild(div);
        }});
        showStatus(`查询完成，共 ${'{'}data.results.length{'}'} 条`);
      }} catch (e) {{
        el.innerHTML = "";
        showStatus(`查询失败：${'{'}e.message{'}'}`, "err");
      }}
    }}

    Promise.all([loadKeywords(), loadHotspots(), loadNotifications()]);
  </script>
</body>
</html>
"""
