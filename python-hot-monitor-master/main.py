import json
import math
import os
import re
import smtplib
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Literal

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import socketio
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    and_,
    create_engine,
    func,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker

load_dotenv()


class Base(DeclarativeBase):
    pass


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./hot_monitor.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Keyword(Base):
    __tablename__ = "keywords"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    text: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, index=True)

    hotspots: Mapped[list["Hotspot"]] = relationship(back_populates="keyword")


class Hotspot(Base):
    __tablename__ = "hotspots"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(1000))
    source: Mapped[str] = mapped_column(String(50), index=True)
    source_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_real: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    relevance: Mapped[int] = mapped_column(Integer, default=0, index=True)
    relevance_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    keyword_mentioned: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    importance: Mapped[str] = mapped_column(String(20), default="low", index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    view_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    like_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retweet_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reply_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    danmaku_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    author_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    author_avatar: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    author_followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    author_verified: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    keyword_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("keywords.id"), nullable=True, index=True)

    keyword: Mapped[Keyword | None] = relationship(back_populates="hotspots")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))
    content: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    hotspot_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Setting(Base):
    __tablename__ = "settings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: str(uuid.uuid4()))
    key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    value: Mapped[str] = mapped_column(Text)


class KeywordCreate(BaseModel):
    text: str
    category: str | None = None


class KeywordUpdate(BaseModel):
    text: str | None = None
    category: str | None = None
    isActive: bool | None = None


class ManualSearchInput(BaseModel):
    query: str
    sources: list[str] = ["twitter", "bing"]


class SingleSettingUpdate(BaseModel):
    value: Any


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)


def calc_hot_score(item: Hotspot) -> float:
    likes = item.like_count or 0
    retweets = item.retweet_count or 0
    views = item.view_count or 0
    return likes * 10 + retweets * 5 + math.log10(max(views, 1)) * 2


IMPORTANCE_ORDER = {"urgent": 0, "high": 1, "medium": 2, "low": 3}


def sort_hotspots(items: list[Hotspot], sort_by: str, sort_order: Literal["asc", "desc"]) -> list[Hotspot]:
    reverse = sort_order == "desc"
    if sort_by == "importance":
        # desc -> urgent first
        return sorted(items, key=lambda x: IMPORTANCE_ORDER.get(x.importance, 99), reverse=not reverse)
    if sort_by == "relevance":
        return sorted(items, key=lambda x: x.relevance, reverse=reverse)
    if sort_by == "hot":
        return sorted(items, key=calc_hot_score, reverse=reverse)
    if sort_by == "publishedAt":
        return sorted(items, key=lambda x: x.published_at or x.created_at, reverse=reverse)
    return sorted(items, key=lambda x: x.created_at, reverse=reverse)


def normalize_url(url: str) -> str:
    return re.sub(r"^https?://www\.", "https://", url.rstrip("/"))


def deduplicate_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in results:
        key = normalize_url(item["url"])
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def safe_json(text: str) -> dict[str, Any] | None:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or start >= end:
        return None
    try:
        return json.loads(text[start : end + 1])
    except Exception:
        return None


def extract_core_terms(keyword: str) -> list[str]:
    parts = [p for p in re.split(r"[\s\-_/\\·]+", keyword) if len(p) >= 2]
    terms = []
    if len(parts) > 1:
        terms.extend(parts)
        for i in range(len(parts) - 1):
            terms.append(parts[i] + " " + parts[i + 1])
    return [t for t in dict.fromkeys(terms) if t.lower() != keyword.lower()]


_expansion_cache: dict[str, list[str]] = {}


def expand_keyword(keyword: str) -> list[str]:
    if keyword in _expansion_cache:
        return _expansion_cache[keyword]
    core_terms = extract_core_terms(keyword)
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        data = [keyword, *core_terms]
        _expansion_cache[keyword] = data
        return data
    prompt = (
        "你是搜索查询扩展专家。给定监控关键词，输出 JSON 数组，包含该词变体、别称、缩写，中英文对应，5-15个。"
        "必须包含原词，不允许泛化词。只输出 JSON 数组。"
    )
    try:
        resp = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-v3.2"),
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": keyword}],
                "temperature": 0.2,
                "max_tokens": 300,
            },
            timeout=25,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(chunk.get("text", "") for chunk in content if isinstance(chunk, dict))
        match = re.search(r"\[[\s\S]*\]", str(content))
        if match:
            parsed = json.loads(match.group(0))
            out = list(dict.fromkeys([keyword, *core_terms, *[str(x).strip() for x in parsed if str(x).strip()]]))
            _expansion_cache[keyword] = out
            return out
    except Exception:
        pass
    data = [keyword, *core_terms]
    _expansion_cache[keyword] = data
    return data


def pre_match_keyword(text: str, expanded_keywords: list[str]) -> dict[str, Any]:
    lower = text.lower()
    matched = [kw for kw in expanded_keywords if kw.lower() in lower]
    return {"matched": len(matched) > 0, "matchedTerms": matched}


def analyze_content(content: str, keyword: str, pre_match: dict[str, Any] | None = None) -> dict[str, Any]:
    match = pre_match or {"matched": False, "matchedTerms": []}
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return {
            "isReal": True,
            "relevance": 50 if match["matched"] else 20,
            "relevanceReason": "未配置 AI 服务，使用默认分数",
            "keywordMentioned": bool(match["matched"]),
            "importance": "low",
            "summary": content[:80] + ("..." if len(content) > 80 else ""),
        }
    prompt = f"""
你是热点内容精准匹配专家。目标关键词：{keyword}
请判断输入内容是否真实、是否直接相关，并输出 JSON:
{{
  "isReal": true/false,
  "relevance": 0-100,
  "relevanceReason": "...",
  "keywordMentioned": true/false,
  "importance": "low/medium/high/urgent",
  "summary": "此内容与关键词的关联"
}}
只输出 JSON。
"""
    try:
        resp = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-v3.2"),
                "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": content[:2000]}],
                "temperature": 0.2,
                "max_tokens": 500,
            },
            timeout=30,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        if isinstance(raw, list):
            raw = "".join(chunk.get("text", "") for chunk in raw if isinstance(chunk, dict))
        parsed = safe_json(str(raw))
        if parsed:
            return {
                "isReal": bool(parsed.get("isReal", True)),
                "relevance": max(0, min(100, int(parsed.get("relevance", 0)))),
                "relevanceReason": str(parsed.get("relevanceReason", ""))[:200],
                "keywordMentioned": bool(parsed.get("keywordMentioned", False)),
                "importance": parsed.get("importance", "low") if parsed.get("importance") in {"low", "medium", "high", "urgent"} else "low",
                "summary": str(parsed.get("summary", ""))[:150],
            }
    except Exception:
        pass
    return {
        "isReal": True,
        "relevance": 30 if match["matched"] else 10,
        "relevanceReason": "AI 分析失败，使用默认分数",
        "keywordMentioned": bool(match["matched"]),
        "importance": "low",
        "summary": content[:80] + ("..." if len(content) > 80 else ""),
    }


def search_bing(query: str) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            "https://www.bing.com/search",
            params={"q": query, "count": 20},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        soup = BeautifulSoup(r.text, "html.parser")
        out = []
        for li in soup.select("li.b_algo"):
            a = li.select_one("h2 a")
            p = li.select_one(".b_caption p")
            if not a:
                continue
            title = a.get_text(strip=True)
            url = a.get("href", "")
            snippet = p.get_text(strip=True) if p else ""
            if title and url.startswith("http"):
                out.append({"title": title, "content": snippet, "url": url, "source": "bing"})
        return out
    except Exception:
        return []


def search_hackernews(query: str) -> list[dict[str, Any]]:
    try:
        one_day_ago = int((datetime.utcnow() - timedelta(days=1)).timestamp())
        r = requests.get(
            "https://hn.algolia.com/api/v1/search",
            params={"query": query, "tags": "story", "hitsPerPage": 20, "numericFilters": f"created_at_i>{one_day_ago}"},
            timeout=15,
        )
        hits = r.json().get("hits", [])
        out = []
        for hit in hits:
            if not (hit.get("url") or hit.get("story_text")):
                continue
            out.append(
                {
                    "title": hit.get("title") or "",
                    "content": hit.get("story_text") or hit.get("title") or "",
                    "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}",
                    "source": "hackernews",
                    "sourceId": hit.get("objectID"),
                    "publishedAt": parse_datetime(hit.get("created_at")) if hit.get("created_at") else None,
                    "commentCount": hit.get("num_comments"),
                    "author": {"name": hit.get("author") or "", "username": hit.get("author") or ""},
                }
            )
        return out
    except Exception:
        return []


def search_bilibili(query: str) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            "https://api.bilibili.com/x/web-interface/search/type",
            params={"keyword": query, "search_type": "video", "order": "pubdate", "page": 1, "pagesize": 20},
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://search.bilibili.com/"},
            timeout=15,
        )
        data = r.json()
        videos = data.get("data", {}).get("result", []) if data.get("code") == 0 else []
        out = []
        for v in videos:
            title = re.sub(r"</?em[^>]*>", "", v.get("title", ""))
            out.append(
                {
                    "title": title,
                    "content": v.get("description") or title,
                    "url": f"https://www.bilibili.com/video/{v.get('bvid', '')}",
                    "source": "bilibili",
                    "sourceId": v.get("bvid"),
                    "publishedAt": datetime.utcfromtimestamp(v.get("pubdate", 0)) if v.get("pubdate") else None,
                    "viewCount": v.get("play"),
                    "likeCount": v.get("like"),
                    "commentCount": v.get("review"),
                    "danmakuCount": v.get("danmaku"),
                    "author": {"name": v.get("author", ""), "username": str(v.get("mid", ""))},
                }
            )
        return out
    except Exception:
        return []


def search_weibo(query: str) -> list[dict[str, Any]]:
    try:
        r = requests.get(
            "https://weibo.com/ajax/side/hotSearch",
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://weibo.com/"},
            timeout=15,
        )
        data = r.json()
        items = data.get("data", {}).get("realtime", []) if data.get("ok") == 1 else []
        out = []
        query_lower = query.lower()
        query_words = [w for w in query_lower.split() if w]
        for item in items:
            word = (item.get("note") or item.get("word") or "").lower()
            is_match = any(q in word or word in q for q in query_words) or query_lower in word or word in query_lower
            if not is_match:
                continue
            topic = item.get("note") or item.get("word")
            out.append(
                {
                    "title": f"🔥 微博热搜: {topic}",
                    "content": f"微博热搜话题「{topic}」，热度 {item.get('num', 0)}",
                    "url": f"https://s.weibo.com/weibo?q=%23{requests.utils.quote(topic)}%23",
                    "source": "weibo",
                    "viewCount": item.get("num", 0),
                }
            )
        return out
    except Exception:
        return []


def search_twitter(query: str) -> list[dict[str, Any]]:
    api_key = os.getenv("TWITTER_API_KEY", "").strip()
    if not api_key:
        return []
    try:
        q = f"{query} -filter:retweets -filter:replies since:{(datetime.utcnow() - timedelta(days=3)).date().isoformat()}"
        r = requests.get(
            "https://api.twitterapi.io/twitter/tweet/advanced_search",
            params={"query": q, "queryType": "Top"},
            headers={"X-API-Key": api_key, "Content-Type": "application/json"},
            timeout=20,
        )
        tweets = r.json().get("tweets", [])
        out = []
        for t in tweets:
            out.append(
                {
                    "title": str(t.get("text", ""))[:100],
                    "content": t.get("text", ""),
                    "url": t.get("url", ""),
                    "source": "twitter",
                    "sourceId": t.get("id"),
                    "publishedAt": parse_datetime(t.get("createdAt")) if t.get("createdAt") else None,
                    "viewCount": t.get("viewCount"),
                    "likeCount": t.get("likeCount"),
                    "retweetCount": t.get("retweetCount"),
                    "replyCount": t.get("replyCount"),
                    "quoteCount": t.get("quoteCount"),
                    "author": {
                        "name": t.get("author", {}).get("name", ""),
                        "username": t.get("author", {}).get("userName", ""),
                        "avatar": t.get("author", {}).get("profilePicture"),
                        "followers": t.get("author", {}).get("followers"),
                        "verified": t.get("author", {}).get("isBlueVerified"),
                    },
                }
            )
        return out
    except Exception:
        return []


def send_hotspot_email(hotspot: Hotspot, keyword: Keyword | None) -> bool:
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    pwd = os.getenv("SMTP_PASS", "").strip()
    to = os.getenv("NOTIFY_EMAIL", "").strip()
    if not host or not user or not pwd or not to:
        return False
    port = int(os.getenv("SMTP_PORT", "587"))
    secure = os.getenv("SMTP_SECURE", "false").lower() == "true"
    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"🔥 热点监控: {hotspot.title[:50]}"
    msg["From"] = user
    msg["To"] = to
    body = f"""
<h2>发现新热点</h2>
<p><b>标题：</b>{hotspot.title}</p>
<p><b>来源：</b>{hotspot.source}</p>
<p><b>重要性：</b>{hotspot.importance}</p>
<p><b>相关性：</b>{hotspot.relevance}</p>
<p><b>关键词：</b>{keyword.text if keyword else "N/A"}</p>
<p><a href="{hotspot.url}">查看原文</a></p>
"""
    msg.attach(MIMEText(body, "html", "utf-8"))
    try:
        if secure:
            with smtplib.SMTP_SSL(host, port) as s:
                s.login(user, pwd)
                s.sendmail(user, [to], msg.as_string())
        else:
            with smtplib.SMTP(host, port) as s:
                s.starttls()
                s.login(user, pwd)
                s.sendmail(user, [to], msg.as_string())
        return True
    except Exception:
        return False


def filter_by_freshness(results: list[dict[str, Any]], max_age_hours: int = 7 * 24) -> list[dict[str, Any]]:
    cutoff = utcnow() - timedelta(hours=max_age_hours)
    out = []
    for item in results:
        published = item.get("publishedAt")
        if not published or published >= cutoff:
            out.append(item)
    return out


def prioritize_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    priority = {"twitter": 1, "weibo": 2, "bilibili": 3, "hackernews": 4, "bing": 5}
    return sorted(results, key=lambda x: priority.get(x.get("source", ""), 99))


def run_hotspot_check() -> dict[str, Any]:
    db = SessionLocal()
    new_count = 0
    try:
        keywords = db.scalars(select(Keyword).where(Keyword.is_active.is_(True))).all()
        for keyword in keywords:
            expanded = expand_keyword(keyword.text)
            all_results = []
            all_results.extend(search_twitter(keyword.text))
            all_results.extend(search_bing(keyword.text))
            all_results.extend(search_hackernews(keyword.text))
            all_results.extend(search_bilibili(keyword.text))
            all_results.extend(search_weibo(keyword.text))
            unique_results = deduplicate_results(all_results)
            fresh_results = filter_by_freshness(unique_results)
            sorted_results = prioritize_results(fresh_results)

            twitter_quota = 15
            other_quota = 10
            twitter_processed = 0
            other_processed = 0

            for item in sorted_results:
                if item.get("source") == "twitter" and twitter_processed >= twitter_quota:
                    continue
                if item.get("source") != "twitter" and other_processed >= other_quota:
                    continue
                if twitter_processed + other_processed >= twitter_quota + other_quota:
                    break

                exists = db.scalar(select(Hotspot).where(and_(Hotspot.url == item["url"], Hotspot.source == item["source"])).limit(1))
                if exists:
                    continue

                full_text = f"{item.get('title', '')}\n{item.get('content', '')}"
                pre = pre_match_keyword(full_text, expanded)
                analysis = analyze_content(full_text, keyword.text, pre)
                if not analysis["isReal"]:
                    continue
                if analysis["relevance"] < 50:
                    continue
                if not analysis["keywordMentioned"] and analysis["relevance"] < 65:
                    continue

                hs = Hotspot(
                    title=item.get("title", "")[:500],
                    content=item.get("content", "")[:10000],
                    url=item.get("url", "")[:1000],
                    source=item.get("source", "")[:50],
                    source_id=item.get("sourceId"),
                    is_real=bool(analysis["isReal"]),
                    relevance=int(analysis["relevance"]),
                    relevance_reason=analysis.get("relevanceReason"),
                    keyword_mentioned=analysis.get("keywordMentioned"),
                    importance=analysis.get("importance", "low"),
                    summary=analysis.get("summary"),
                    view_count=item.get("viewCount"),
                    like_count=item.get("likeCount"),
                    retweet_count=item.get("retweetCount"),
                    reply_count=item.get("replyCount"),
                    comment_count=item.get("commentCount"),
                    quote_count=item.get("quoteCount"),
                    danmaku_count=item.get("danmakuCount"),
                    author_name=(item.get("author") or {}).get("name"),
                    author_username=(item.get("author") or {}).get("username"),
                    author_avatar=(item.get("author") or {}).get("avatar"),
                    author_followers=(item.get("author") or {}).get("followers"),
                    author_verified=(item.get("author") or {}).get("verified"),
                    published_at=item.get("publishedAt"),
                    keyword_id=keyword.id,
                )
                db.add(hs)
                db.flush()
                db.add(
                    Notification(
                        type="hotspot",
                        title=f"发现新热点: {hs.title[:50]}",
                        content=hs.summary or hs.content[:100],
                        hotspot_id=hs.id,
                    )
                )
                db.commit()
                new_count += 1
                hs_dict = hotspot_to_dict(hs, db)
                emit_event_sync("hotspot:new", hs_dict, room=f"keyword:{keyword.text}")
                emit_event_sync(
                    "notification",
                    {
                        "type": "hotspot",
                        "title": "发现新热点",
                        "content": hs.title,
                        "hotspotId": hs.id,
                        "importance": hs.importance,
                    },
                )

                if hs.source == "twitter":
                    twitter_processed += 1
                else:
                    other_processed += 1

                if hs.importance in {"high", "urgent"}:
                    send_hotspot_email(hs, keyword)
        return {"newHotspots": new_count}
    finally:
        db.close()


def hotspot_to_dict(h: Hotspot, db: Session) -> dict[str, Any]:
    kw = db.scalar(select(Keyword).where(Keyword.id == h.keyword_id)) if h.keyword_id else None
    return {
        "id": h.id,
        "title": h.title,
        "content": h.content,
        "url": h.url,
        "source": h.source,
        "sourceId": h.source_id,
        "isReal": h.is_real,
        "relevance": h.relevance,
        "relevanceReason": h.relevance_reason,
        "keywordMentioned": h.keyword_mentioned,
        "importance": h.importance,
        "summary": h.summary,
        "viewCount": h.view_count,
        "likeCount": h.like_count,
        "retweetCount": h.retweet_count,
        "replyCount": h.reply_count,
        "commentCount": h.comment_count,
        "quoteCount": h.quote_count,
        "danmakuCount": h.danmaku_count,
        "authorName": h.author_name,
        "authorUsername": h.author_username,
        "authorAvatar": h.author_avatar,
        "authorFollowers": h.author_followers,
        "authorVerified": h.author_verified,
        "publishedAt": h.published_at.isoformat() if h.published_at else None,
        "createdAt": h.created_at.isoformat(),
        "keywordId": h.keyword_id,
        "keyword": {"id": kw.id, "text": kw.text, "category": kw.category} if kw else None,
    }


app = FastAPI(title="Python Hot Monitor")
scheduler = BackgroundScheduler(timezone="UTC")
sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@sio.event
async def connect(sid, environ, auth):
    return True


@sio.event
async def subscribe(sid, keywords):
    if isinstance(keywords, list):
        for kw in keywords:
            await sio.enter_room(sid, f"keyword:{kw}")


@sio.event
async def unsubscribe(sid, keywords):
    if isinstance(keywords, list):
        for kw in keywords:
            await sio.leave_room(sid, f"keyword:{kw}")


def emit_event_sync(event: str, data: dict[str, Any], room: str | None = None) -> None:
    try:
        asyncio.run(sio.emit(event, data, room=room))
    except RuntimeError:
        loop = asyncio.get_event_loop()
        loop.create_task(sio.emit(event, data, room=room))


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(status_code=exc.status_code, content={"error": detail})


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": "Internal server error"})


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    if not scheduler.running:
        scheduler.add_job(run_hotspot_check, "cron", minute="*/30", id="hotspot_check", replace_existing=True)
        scheduler.start()


@app.on_event("shutdown")
def shutdown():
    if scheduler.running:
        scheduler.shutdown(wait=False)


@app.get("/api/health")
def health():
    return {"status": "ok", "timestamp": utcnow().isoformat()}


@app.post("/api/check-hotspots")
def check_hotspots():
    return {"message": "Hotspot check completed", **run_hotspot_check()}


@app.get("/api/keywords")
def get_keywords(db: Session = Depends(get_db)):
    kws = db.scalars(select(Keyword).order_by(Keyword.created_at.desc())).all()
    data = []
    for k in kws:
        count = db.scalar(select(func.count(Hotspot.id)).where(Hotspot.keyword_id == k.id)) or 0
        data.append(
            {
                "id": k.id,
                "text": k.text,
                "category": k.category,
                "isActive": k.is_active,
                "createdAt": k.created_at.isoformat(),
                "updatedAt": k.updated_at.isoformat(),
                "_count": {"hotspots": int(count)},
            }
        )
    return data


@app.get("/api/keywords/{keyword_id}")
def get_keyword(keyword_id: str, db: Session = Depends(get_db)):
    kw = db.scalar(select(Keyword).where(Keyword.id == keyword_id))
    if not kw:
        raise HTTPException(status_code=404, detail="Keyword not found")
    hotspots = db.scalars(select(Hotspot).where(Hotspot.keyword_id == kw.id).order_by(Hotspot.created_at.desc()).limit(20)).all()
    return {
        "id": kw.id,
        "text": kw.text,
        "category": kw.category,
        "isActive": kw.is_active,
        "createdAt": kw.created_at.isoformat(),
        "updatedAt": kw.updated_at.isoformat(),
        "hotspots": [hotspot_to_dict(h, db) for h in hotspots],
    }


@app.post("/api/keywords", status_code=201)
def create_keyword(payload: KeywordCreate, db: Session = Depends(get_db)):
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Keyword text is required")
    kw = Keyword(text=text, category=(payload.category.strip() if payload.category else None))
    db.add(kw)
    try:
        db.commit()
        db.refresh(kw)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Keyword already exists")
    return {
        "id": kw.id,
        "text": kw.text,
        "category": kw.category,
        "isActive": kw.is_active,
        "createdAt": kw.created_at.isoformat(),
        "updatedAt": kw.updated_at.isoformat(),
    }


@app.put("/api/keywords/{keyword_id}")
def update_keyword(keyword_id: str, payload: KeywordUpdate, db: Session = Depends(get_db)):
    kw = db.scalar(select(Keyword).where(Keyword.id == keyword_id))
    if not kw:
        raise HTTPException(status_code=404, detail="Keyword not found")
    if payload.text is not None:
        kw.text = payload.text.strip()
    if payload.category is not None:
        kw.category = payload.category.strip() or None
    if payload.isActive is not None:
        kw.is_active = payload.isActive
    kw.updated_at = utcnow()
    try:
        db.commit()
        db.refresh(kw)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Keyword already exists")
    return {
        "id": kw.id,
        "text": kw.text,
        "category": kw.category,
        "isActive": kw.is_active,
        "createdAt": kw.created_at.isoformat(),
        "updatedAt": kw.updated_at.isoformat(),
    }


@app.delete("/api/keywords/{keyword_id}", status_code=204)
def delete_keyword(keyword_id: str, db: Session = Depends(get_db)):
    kw = db.scalar(select(Keyword).where(Keyword.id == keyword_id))
    if not kw:
        raise HTTPException(status_code=404, detail="Keyword not found")
    db.delete(kw)
    db.commit()
    return None


@app.patch("/api/keywords/{keyword_id}/toggle")
def toggle_keyword(keyword_id: str, db: Session = Depends(get_db)):
    kw = db.scalar(select(Keyword).where(Keyword.id == keyword_id))
    if not kw:
        raise HTTPException(status_code=404, detail="Keyword not found")
    kw.is_active = not kw.is_active
    kw.updated_at = utcnow()
    db.commit()
    db.refresh(kw)
    return {
        "id": kw.id,
        "text": kw.text,
        "category": kw.category,
        "isActive": kw.is_active,
        "createdAt": kw.created_at.isoformat(),
        "updatedAt": kw.updated_at.isoformat(),
    }


@app.get("/api/hotspots")
def get_hotspots(
    page: int = 1,
    limit: int = 20,
    source: str | None = None,
    importance: str | None = None,
    keywordId: str | None = None,
    isReal: str | None = None,
    timeRange: str | None = None,
    timeFrom: str | None = None,
    timeTo: str | None = None,
    sortBy: str = "createdAt",
    sortOrder: str = "desc",
    db: Session = Depends(get_db),
):
    stmt = select(Hotspot)
    if source:
        stmt = stmt.where(Hotspot.source == source)
    if importance:
        stmt = stmt.where(Hotspot.importance == importance)
    if keywordId:
        stmt = stmt.where(Hotspot.keyword_id == keywordId)
    if isReal in {"true", "false"}:
        stmt = stmt.where(Hotspot.is_real.is_(isReal == "true"))
    if timeRange:
        now = utcnow()
        if timeRange == "1h":
            stmt = stmt.where(Hotspot.created_at >= now - timedelta(hours=1))
        elif timeRange == "today":
            day_start = datetime(now.year, now.month, now.day)
            stmt = stmt.where(Hotspot.created_at >= day_start)
        elif timeRange == "7d":
            stmt = stmt.where(Hotspot.created_at >= now - timedelta(days=7))
        elif timeRange == "30d":
            stmt = stmt.where(Hotspot.created_at >= now - timedelta(days=30))
    else:
        if timeFrom:
            stmt = stmt.where(Hotspot.created_at >= parse_datetime(timeFrom))
        if timeTo:
            stmt = stmt.where(Hotspot.created_at <= parse_datetime(timeTo))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = "asc" if sortOrder == "asc" else "desc"
    needs_memory_sort = sortBy in {"importance", "hot"}
    start = (page - 1) * limit

    if needs_memory_sort:
        all_items = db.scalars(stmt).all()
        ordered = sort_hotspots(all_items, sortBy, order)
        sliced = ordered[start : start + limit]
    else:
        if sortBy == "publishedAt":
            stmt = stmt.order_by(Hotspot.published_at.asc() if order == "asc" else Hotspot.published_at.desc(), Hotspot.created_at.desc())
        elif sortBy == "relevance":
            stmt = stmt.order_by(Hotspot.relevance.asc() if order == "asc" else Hotspot.relevance.desc())
        else:
            stmt = stmt.order_by(Hotspot.created_at.asc() if order == "asc" else Hotspot.created_at.desc())
        sliced = db.scalars(stmt.offset(start).limit(limit)).all()

    return {
        "data": [hotspot_to_dict(h, db) for h in sliced],
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "totalPages": math.ceil(total / max(1, limit)),
        },
    }


@app.get("/api/hotspots/stats")
def hotspot_stats(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(Hotspot.id))) or 0
    day_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today = db.scalar(select(func.count(Hotspot.id)).where(Hotspot.created_at >= day_start)) or 0
    urgent = db.scalar(select(func.count(Hotspot.id)).where(Hotspot.importance == "urgent")) or 0
    by_source_raw = db.execute(select(Hotspot.source, func.count(Hotspot.id)).group_by(Hotspot.source)).all()
    return {"total": int(total), "today": int(today), "urgent": int(urgent), "bySource": {k: int(v) for k, v in by_source_raw}}


@app.get("/api/hotspots/{hotspot_id}")
def get_hotspot(hotspot_id: str, db: Session = Depends(get_db)):
    hs = db.scalar(select(Hotspot).where(Hotspot.id == hotspot_id))
    if not hs:
        raise HTTPException(status_code=404, detail="Hotspot not found")
    return hotspot_to_dict(hs, db)


@app.post("/api/hotspots/search")
def manual_search(payload: ManualSearchInput, db: Session = Depends(get_db)):
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="Query is required")
    results: list[dict[str, Any]] = []
    if "twitter" in payload.sources:
        results.extend(search_twitter(payload.query))
    if "bing" in payload.sources:
        results.extend(search_bing(payload.query))
    if "hackernews" in payload.sources:
        results.extend(search_hackernews(payload.query))
    if "bilibili" in payload.sources:
        results.extend(search_bilibili(payload.query))
    if "weibo" in payload.sources:
        results.extend(search_weibo(payload.query))

    analyzed = []
    for item in results[:10]:
        full_text = f"{item.get('title', '')} {item.get('content', '')}"
        analyzed.append({**item, "analysis": analyze_content(full_text, payload.query)})
    return {"results": analyzed}


@app.delete("/api/hotspots/{hotspot_id}", status_code=204)
def delete_hotspot(hotspot_id: str, db: Session = Depends(get_db)):
    hs = db.scalar(select(Hotspot).where(Hotspot.id == hotspot_id))
    if not hs:
        raise HTTPException(status_code=404, detail="Hotspot not found")
    db.delete(hs)
    db.commit()
    return None


@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    rows = db.scalars(select(Setting)).all()
    return {row.key: row.value for row in rows}


@app.put("/api/settings")
def update_settings(payload: dict[str, Any], db: Session = Depends(get_db)):
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid settings format")
    for k, v in payload.items():
        row = db.scalar(select(Setting).where(Setting.key == k))
        if row:
            row.value = str(v)
        else:
            db.add(Setting(key=k, value=str(v)))
    db.commit()
    return {"message": "Settings updated"}


@app.get("/api/settings/{key}")
def get_setting(key: str, db: Session = Depends(get_db)):
    row = db.scalar(select(Setting).where(Setting.key == key))
    if not row:
        raise HTTPException(status_code=404, detail="Setting not found")
    return {"key": row.key, "value": row.value}


@app.put("/api/settings/{key}")
def update_setting(key: str, payload: SingleSettingUpdate, db: Session = Depends(get_db)):
    row = db.scalar(select(Setting).where(Setting.key == key))
    if row:
        row.value = str(payload.value)
    else:
        row = Setting(key=key, value=str(payload.value))
        db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "key": row.key, "value": row.value}


@app.get("/api/notifications")
def get_notifications(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    unreadOnly: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(Notification)
    if unreadOnly == "true":
        stmt = stmt.where(Notification.is_read.is_(False))
    all_items = db.scalars(stmt.order_by(Notification.created_at.desc())).all()
    total = len(all_items)
    unread_count = db.scalar(select(func.count(Notification.id)).where(Notification.is_read.is_(False))) or 0
    start = (page - 1) * limit
    rows = all_items[start : start + limit]
    return {
        "data": [
            {
                "id": n.id,
                "type": n.type,
                "title": n.title,
                "content": n.content,
                "isRead": n.is_read,
                "hotspotId": n.hotspot_id,
                "createdAt": n.created_at.isoformat(),
            }
            for n in rows
        ],
        "unreadCount": int(unread_count),
        "pagination": {"page": page, "limit": limit, "total": total, "totalPages": math.ceil(total / limit)},
    }


@app.patch("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, db: Session = Depends(get_db)):
    n = db.scalar(select(Notification).where(Notification.id == notification_id))
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return {
        "id": n.id,
        "type": n.type,
        "title": n.title,
        "content": n.content,
        "isRead": n.is_read,
        "hotspotId": n.hotspot_id,
        "createdAt": n.created_at.isoformat(),
    }


@app.patch("/api/notifications/read-all")
def mark_all_notifications_read(db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return {"message": "All notifications marked as read"}


@app.delete("/api/notifications/{notification_id}", status_code=204)
def delete_notification(notification_id: str, db: Session = Depends(get_db)):
    n = db.scalar(select(Notification).where(Notification.id == notification_id))
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.delete(n)
    db.commit()
    return None


@app.delete("/api/notifications")
def clear_notifications(db: Session = Depends(get_db)):
    db.query(Notification).delete()
    db.commit()
    return {"message": "All notifications deleted"}


app = socketio.ASGIApp(sio, other_asgi_app=app)
