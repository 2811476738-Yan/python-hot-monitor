from datetime import datetime, timedelta
from types import SimpleNamespace

from main import calc_hot_score, sort_hotspots


def _item(**kwargs):
    now = datetime.utcnow()
    base = {
        "like_count": 0,
        "retweet_count": 0,
        "view_count": 0,
        "importance": "low",
        "relevance": 0,
        "published_at": now,
        "created_at": now,
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_calc_hot_score_like_weight_dominates():
    a = _item(like_count=100, retweet_count=1, view_count=100)
    b = _item(like_count=10, retweet_count=10, view_count=100000)
    assert calc_hot_score(a) > calc_hot_score(b)


def test_sort_importance_desc_urgent_first():
    items = [_item(importance="low"), _item(importance="urgent"), _item(importance="high")]
    out = sort_hotspots(items, "importance", "desc")
    assert [x.importance for x in out] == ["urgent", "high", "low"]


def test_sort_published_at_desc():
    now = datetime.utcnow()
    items = [
        _item(published_at=now - timedelta(hours=2)),
        _item(published_at=now),
        _item(published_at=now - timedelta(hours=1)),
    ]
    out = sort_hotspots(items, "publishedAt", "desc")
    assert out[0].published_at == now
