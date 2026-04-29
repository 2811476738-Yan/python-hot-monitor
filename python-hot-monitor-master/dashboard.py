import os
from datetime import datetime

import requests
import streamlit as st

API_BASE = os.getenv("API_BASE", "http://localhost:3001/api")

st.set_page_config(page_title="Python Hot Monitor", layout="wide")
st.title("AI 热点监控（纯 Python 版）")


def api_get(path: str, params: dict | None = None):
    r = requests.get(f"{API_BASE}{path}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def api_post(path: str, payload: dict):
    r = requests.post(f"{API_BASE}{path}", json=payload, timeout=60)
    r.raise_for_status()
    return r.json()


def api_put(path: str, payload: dict):
    r = requests.put(f"{API_BASE}{path}", json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def api_patch(path: str, payload: dict | None = None):
    r = requests.patch(f"{API_BASE}{path}", json=payload or {}, timeout=30)
    r.raise_for_status()
    return r.json()


tab1, tab2, tab3, tab4 = st.tabs(["关键词", "热点", "通知", "设置"])

with tab1:
    st.subheader("关键词管理")
    with st.form("create_keyword"):
        text = st.text_input("关键词")
        category = st.text_input("分类（可选）")
        submitted = st.form_submit_button("新增")
        if submitted:
            try:
                api_post("/keywords", {"text": text, "category": category or None})
                st.success("关键词已新增")
            except Exception as e:
                st.error(str(e))

    try:
        keywords = api_get("/keywords")
        for k in keywords:
            c1, c2, c3 = st.columns([4, 2, 2])
            c1.write(f"**{k['text']}**  ({k.get('category') or '未分类'})")
            c2.write(f"热点数: {k.get('_count', {}).get('hotspots', 0)}")
            if c3.button("切换启用", key=f"toggle_{k['id']}"):
                api_patch(f"/keywords/{k['id']}/toggle")
                st.rerun()
    except Exception as e:
        st.error(f"加载关键词失败: {e}")

with tab2:
    st.subheader("热点列表")
    col1, col2, col3, col4 = st.columns(4)
    source = col1.selectbox("来源", ["", "twitter", "bing", "hackernews", "bilibili", "weibo"])
    importance = col2.selectbox("重要性", ["", "low", "medium", "high", "urgent"])
    sort_by = col3.selectbox("排序", ["createdAt", "publishedAt", "importance", "relevance", "hot"])
    sort_order = col4.selectbox("顺序", ["desc", "asc"])

    if st.button("手动检查热点"):
        try:
            data = api_post("/check-hotspots", {})
            st.success(f"检查完成，新发现 {data.get('newHotspots', 0)} 条")
        except Exception as e:
            st.error(str(e))

    try:
        hotspots = api_get(
            "/hotspots",
            params={
                "page": 1,
                "limit": 100,
                "source": source or None,
                "importance": importance or None,
                "sortBy": sort_by,
                "sortOrder": sort_order,
            },
        )["data"]
        for h in hotspots:
            st.markdown(f"### {h['title']}")
            st.write(f"来源: `{h['source']}` | 重要性: `{h['importance']}` | 相关性: `{h['relevance']}`")
            st.write(h.get("summary") or h.get("content", "")[:150])
            st.markdown(f"[查看原文]({h['url']})")
            st.divider()
    except Exception as e:
        st.error(f"加载热点失败: {e}")

with tab3:
    st.subheader("通知")
    c1, c2 = st.columns(2)
    if c1.button("全部标记已读"):
        try:
            api_patch("/notifications/read-all")
            st.success("已标记")
        except Exception as e:
            st.error(str(e))
    if c2.button("清空通知"):
        try:
            requests.delete(f"{API_BASE}/notifications", timeout=30).raise_for_status()
            st.success("已清空")
        except Exception as e:
            st.error(str(e))

    try:
        data = api_get("/notifications", params={"page": 1, "limit": 100})
        st.caption(f"未读: {data.get('unreadCount', 0)}")
        for n in data.get("data", []):
            st.write(f"[{n['type']}] {n['title']} - {datetime.fromisoformat(n['createdAt']).strftime('%Y-%m-%d %H:%M:%S')}")
    except Exception as e:
        st.error(f"加载通知失败: {e}")

with tab4:
    st.subheader("系统设置")
    try:
        settings = api_get("/settings")
    except Exception:
        settings = {}
    with st.form("settings_form"):
        check_interval = st.text_input("check_interval_minutes", value=settings.get("check_interval_minutes", "30"))
        min_relevance = st.text_input("min_relevance", value=settings.get("min_relevance", "50"))
        save = st.form_submit_button("保存设置")
        if save:
            try:
                api_put("/settings", {"check_interval_minutes": check_interval, "min_relevance": min_relevance})
                st.success("设置已保存")
            except Exception as e:
                st.error(str(e))
