# -*- coding: utf-8 -*-
"""events.py — 事件时间戳对齐与标记（2026-12-04）

用户要求：「不要忘了对准时间戳加标记」

设计三件事：
  ① 事件时间源（按可信度排序）
     - OKX instruments 的 `listTime`（官方上市时间，最准）← 需 API
     - OKX 公告的 `pTime`（公告发布时间，次准）← 已有本地数据
     - 首根 K 线时间（实际可交易时刻，兜底）
  ② 对齐：事件 ts → K 线索引（用 searchsorted，不前视）
  ③ 标记：给任意 K 线 df 加 4 列
     - `is_event`     0/1   当日/当根是否事件
     - `event_type`   类别   listing / delisting / econ / news
     - `event_dir`    -1/0/+1 事件方向（利空/中性/利多）
     - `hours_since`  float 距最近事件的小时数（NaN = 无事件）
     - `event_decay`  float exp(-hours/24) 事件影响衰减

关键纪律：
  - **事件时间必须 <= K 线时间**（不能用未来事件标过去）
  - 同一根 K 线可命中多个事件 → 取"最强"的（listing > delisting > econ > news）
  - `hours_since` 只在事件后 window 内有效（超过则 NaN，避免远期污染）
"""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone

import numpy as np
import pandas as pd

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# ── 事件源 ──
def load_listing_events() -> list:
    """OKX 上币公告 → 事件列表（ts 用公告 pTime）"""
    p = os.path.join(OUT, "news_okx_listing.json")
    if not os.path.exists(p):
        return []
    d = json.load(open(p, encoding="utf-8"))
    evs = []
    import re
    for r in d.get("data") or []:
        t = r.get("title") or ""
        tl = t.lower()
        if "perpetual" in tl or "margin" in tl:
            continue
        if not ("list" in tl or "launch" in tl):
            continue
        codes = re.findall(r"\(([A-Z0-9]{2,10})\)", t) or \
            re.findall(r"(?:launch|list)\s+([A-Z0-9]{2,10})", t)
        codes = [c.upper() for c in codes if c.upper() not in
                 ("USDC", "USDT", "USD", "PERPETUAL", "SPOT", "THE", "NEW", "FOR", "AND")]
        ts = r.get("ts") or 0
        if not codes or not ts:
            continue
        evs.append({"ts": int(ts), "type": "listing", "dir": 1,
                    "codes": codes, "title": t[:100],
                    "strength": 3 if "launch" in tl else 2})
    return evs


def load_delisting_events() -> list:
    p = os.path.join(OUT, "news_okx_delisting.json")
    if not os.path.exists(p):
        return []
    d = json.load(open(p, encoding="utf-8"))
    evs = []
    for r in d.get("data") or []:
        if not r.get("ts"):
            continue
        evs.append({"ts": int(r["ts"]), "type": "delisting", "dir": -1,
                    "codes": [], "title": (r.get("title") or "")[:100], "strength": 3})
    return evs


def load_econ_events(impact_filter=("High",)) -> list:
    """经济日历（只保留 High impact）"""
    p = os.path.join(OUT, "news_econ_calendar.json")
    if not os.path.exists(p):
        return []
    d = json.load(open(p, encoding="utf-8"))
    evs = []
    for r in d.get("data") or []:
        if not r.get("ts"):
            continue
        imp = (r.get("impact") or "").strip()
        if impact_filter and imp not in impact_filter:
            continue
        evs.append({"ts": int(r["ts"]), "type": "econ", "dir": 0,
                    "codes": [], "title": (r.get("title") or "")[:80],
                    "country": r.get("country") or "", "strength": 2})
    return evs


def load_news_events(crypto_only=True) -> list:
    p = os.path.join(OUT, "news_crypto.json")
    if not os.path.exists(p):
        return []
    d = json.load(open(p, encoding="utf-8"))
    evs = []
    for r in d.get("data") or []:
        if not r.get("ts"):
            continue
        if crypto_only and r.get("kw") != "crypto":
            continue
        evs.append({"ts": int(r["ts"]), "type": "news", "dir": 0,
                    "codes": [], "title": (r.get("title") or "")[:100], "strength": 1})
    return evs


def all_events(types=("listing", "delisting", "econ", "news")) -> list:
    evs = []
    if "listing" in types:
        evs += load_listing_events()
    if "delisting" in types:
        evs += load_delisting_events()
    if "econ" in types:
        evs += load_econ_events()
    if "news" in types:
        evs += load_news_events()
    evs.sort(key=lambda x: x["ts"])
    return evs


# ── 标记 ──
TYPE_PRIORITY = {"listing": 4, "delisting": 3, "econ": 2, "news": 1}


def mark_events(df: pd.DataFrame, events: list, window_hours: int = 48,
                code: str | None = None) -> pd.DataFrame:
    """给 K 线 df（index=UTC DatetimeIndex）加事件标记列

    code: 若指定，只标记与该币相关的事件（listing/delisting 的 codes）
    """
    df = df.copy()
    n = len(df)
    df["is_event"] = 0
    df["event_type"] = ""
    df["event_dir"] = 0
    df["event_strength"] = 0
    df["hours_since"] = np.nan
    df["event_decay"] = 0.0

    # 只保留 <= df 最后时间的事件（不能用未来）
    if n == 0:
        return df
    last_ts = int(df.index[-1].timestamp() * 1000)
    evs = [e for e in events if e["ts"] <= last_ts]
    if code:
        evs = [e for e in evs if not e["codes"] or code.upper() in e["codes"]]

    if not evs:
        return df

    # 事件 ts → 最近的 K 线位置（不晚于事件时间的最后一根；事件发生后的第一根也算）
    idx = np.array([int(t.timestamp() * 1000) for t in df.index])
    pos = np.searchsorted(idx, [e["ts"] for e in evs], side="left")

    # 同一根 K 线多事件 → 取优先级最高 / 最强
    for k, e in enumerate(evs):
        p = int(min(max(pos[k], 0), n - 1))
        if p >= n:
            continue
        pr = TYPE_PRIORITY.get(e["type"], 0)
        cur_pr = TYPE_PRIORITY.get(df["event_type"].iat[p], 0) if df["event_type"].iat[p] else -1
        if pr > cur_pr or (pr == cur_pr and e.get("strength", 0) > df["event_strength"].iat[p]):
            df.iloc[p, df.columns.get_loc("is_event")] = 1
            df.iloc[p, df.columns.get_loc("event_type")] = e["type"]
            df.iloc[p, df.columns.get_loc("event_dir")] = e.get("dir", 0)
            df.iloc[p, df.columns.get_loc("event_strength")] = e.get("strength", 1)

    # hours_since / decay：对每根 K 线找"最近一次过去事件"
    ev_ts = np.array([e["ts"] for e in evs], dtype=np.int64)
    order = np.argsort(ev_ts)
    ev_ts = ev_ts[order]
    for i in range(n):
        j = np.searchsorted(ev_ts, idx[i], side="right") - 1
        if j < 0:
            continue
        h = (idx[i] - ev_ts[j]) / 3_600_000.0
        if 0 <= h <= window_hours:
            df.iloc[i, df.columns.get_loc("hours_since")] = h
            df.iloc[i, df.columns.get_loc("event_decay")] = float(np.exp(-h / 24.0))
    return df


def event_summary(events: list) -> dict:
    """事件统计（给报告用）"""
    from collections import Counter
    c = Counter(e["type"] for e in events)
    return {"total": len(events), "by_type": dict(c),
            "range": ([datetime.fromtimestamp(min(e["ts"] for e in events) / 1000, timezone.utc).strftime("%Y-%m-%d"),
                       datetime.fromtimestamp(max(e["ts"] for e in events) / 1000, timezone.utc).strftime("%Y-%m-%d")]
                      if events else None)}


if __name__ == "__main__":
    evs = all_events()
    print(json.dumps(event_summary(evs), ensure_ascii=False, indent=1))
    print()
    print("最近 5 条事件:")
    for e in evs[-5:]:
        dt = datetime.fromtimestamp(e["ts"] / 1000, timezone.utc).strftime("%m-%d %H:%M")
        print("  %s [%s%s] %s" % (dt, e["type"], ("/%s" % ",".join(e["codes"])) if e["codes"] else "",
                                  e["title"][:60]))
