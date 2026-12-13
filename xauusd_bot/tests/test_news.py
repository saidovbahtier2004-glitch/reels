import time

from app.engine.news_filter import NewsFilter, parse_events

SAMPLE = [  # ForexFactory weekly export format
    {"title": "Non-Farm Employment Change", "country": "USD", "date": "2025-03-07T08:30:00-05:00",
     "impact": "High", "forecast": "160K", "previous": "143K"},
    {"title": "German Factory Orders", "country": "EUR", "date": "2025-03-07T02:00:00-05:00", "impact": "Medium"},
    {"title": "Unemployment Claims", "country": "USD", "date": "2025-03-06T08:30:00-05:00", "impact": "Medium"},
    {"title": "Fed Chair Powell Speaks", "country": "USD", "date": "2025-03-07T12:30:00-05:00", "impact": "High"},
]


def ts(s):
    import pandas as pd
    return int(pd.Timestamp(s).timestamp())


def test_parse_and_relevance():
    ev = parse_events(SAMPLE)
    assert len(ev) == 4
    nfp = [e for e in ev if "Non-Farm" in e.title][0]
    assert nfp.time == ts("2025-03-07T13:30:00Z")
    rel = {e.title: e.relevant for e in ev}
    assert rel["Non-Farm Employment Change"] and rel["Unemployment Claims"] and rel["Fed Chair Powell Speaks"]
    assert not rel["German Factory Orders"]


def test_blocking_window():
    nf = NewsFilter(None, None, 30, 30)
    nf.load_static(SAMPLE)
    assert nf.check(ts("2025-03-07T13:05:00Z"))[0]           # 25 min before NFP
    assert nf.check(ts("2025-03-07T13:55:00Z"))[0]           # 25 min after
    assert not nf.check(ts("2025-03-07T15:00:00Z"))[0]
    blocked, why = nf.check(ts("2025-03-06T13:40:00Z"))      # claims
    assert blocked and "Unemployment Claims" in why


def test_fail_closed_when_calendar_missing():
    nf = NewsFilter(None, None, fail_closed=True)
    blocked, why = nf.check(int(time.time()))
    assert blocked and "unavailable" in why
    nf2 = NewsFilter(None, None, fail_closed=False)
    assert not nf2.check(int(time.time()))[0]
