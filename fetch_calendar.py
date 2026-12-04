# -*- coding: utf-8 -*-
"""fetch_calendar.py — 经济日历采集（多源，每天累积成历史）

2026-12-04 响应"像金十那样的可能有比他的更详细"

四源（全部免费）：
  ① NASDAQ 财经日历（当天，含 actual/consensus/previous/description）← 最详细
  ② ForexFactory 本周（106 条，含 impact 级别）
  ③ FMP 经济日历（需免费 key；有 key 时自动启用，支持历史区间）
  ④ OKX 公告（已由 fetch_news.py 采集）

设计：每天跑 → 增量入库 → 累积 3 个月即有完整历史
输出：data/calendar_<source>.json（按 ts 去重）
"""
from __future__ import annotations
import json
import os
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

# FMP 免费 key（用户注册后填这里，或设环境变量 FMP_KEY）
FMP_KEY = os.environ.get("FMP_KEY", "")


def _get(url: str, timeout: int = 30, retries: int = 3, headers: dict = None) -> dict | list:
    hdr = {"User-Agent": UA, "Accept": "application/json, text/plain, */*"}
    if headers:
        hdr.update(headers)
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", errors="replace"))
        except Exception as e:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def _load(fn: str) -> list:
    p = os.path.join(OUT, fn)
    if os.path.exists(p):
        try:
            return json.load(open(p, encoding="utf-8")).get("data") or []
        except Exception:
            return []
    return []


def _merge_save(fn: str, rows: list, key: str, meta: dict):
    old = _load(fn)
    seen, merged = set(), []
    for r in old + rows:
        k = r.get(key)
        if k is None or k in seen:
            continue
        seen.add(k)
        merged.append(r)
    merged.sort(key=lambda x: x.get("ts") or 0)
    os.makedirs(OUT, exist_ok=True)
    out = {"n": len(merged), "data": merged,
           "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    out.update(meta)
    p = os.path.join(OUT, fn)
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return p, len(merged), os.path.getsize(p)


# ── ① NASDAQ（当天，最详细）──
def fetch_nasdaq(date: str = None) -> list:
    d = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    url = "https://api.nasdaq.com/api/calendar/economicevents?date=%s" % d
    j = _get(url, headers={"Referer": "https://www.nasdaq.com/market-activity/economic-calendar",
                           "Origin": "https://www.nasdaq.com"})
    rows = ((j or {}).get("data") or {}).get("rows") or []
    out = []
    for r in rows:
        gmt = r.get("gmt") or ""
        # gmt 形如 "24H" 或 "12:30"（美东）；无精确日期时用查询日
        ts = 0
        if ":" in gmt:
            try:
                hh, mm = gmt.split(":")[:2]
                hh = int(hh)
                if hh < 24:
                    dt = datetime.strptime(d, "%Y-%m-%d").replace(hour=hh, minute=int(mm),
                                                                  tzinfo=timezone.utc)
                    ts = int(dt.timestamp() * 1000)
            except Exception:
                pass
        if not ts:
            ts = int(datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
        out.append({
            "ts": ts, "date": d, "gmt": gmt,
            "country": r.get("country") or "",
            "title": (r.get("eventName") or "")[:200],
            "actual": r.get("actual") or "",
            "consensus": r.get("consensus") or "",
            "previous": r.get("previous") or "",
            "desc": (r.get("description") or "")[:300],
            "impact": "",   # NASDAQ 不提供 impact 级别
        })
    return out


# ── ② ForexFactory（本周，含 impact）──
def fetch_ff() -> list:
    j = _get("https://nfs.faireconomy.media/ff_calendar_thisweek.json")
    out = []
    for it in (j if isinstance(j, list) else []):
        try:
            dt = datetime.strptime(it.get("date", ""), "%Y-%m-%dT%H:%M:%S%z")
            ts = int(dt.timestamp() * 1000)
        except Exception:
            ts = 0
        out.append({
            "ts": ts, "country": it.get("country") or "",
            "title": (it.get("title") or "")[:200],
            "impact": it.get("impact") or "",
            "actual": it.get("actual") or "",
            "forecast": it.get("forecast") or "",
            "previous": it.get("previous") or "",
            "source": "forexfactory",
        })
    return out


# ── ③ FMP（需 key，支持历史）──
def fetch_fmp(days_back: int = 30) -> list:
    if not FMP_KEY:
        return []
    to = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    frm = (datetime.now(timezone.utc).timestamp() - days_back * 86400)
    frm_s = datetime.fromtimestamp(frm, timezone.utc).strftime("%Y-%m-%d")
    url = ("https://financialmodelingprep.com/api/v3/economic_calendar?from=%s&to=%s&apikey=%s"
           % (frm_s, to, FMP_KEY))
    j = _get(url)
    out = []
    for it in (j if isinstance(j, list) else []):
        try:
            dt = datetime.strptime(it.get("date", "")[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            ts = int(dt.timestamp() * 1000)
        except Exception:
            ts = 0
        out.append({
            "ts": ts, "country": it.get("country") or "",
            "title": (it.get("event") or "")[:200],
            "impact": "", "actual": str(it.get("actual") or ""),
            "forecast": str(it.get("estimate") or ""), "previous": str(it.get("previous") or ""),
            "source": "fmp",
        })
    return out


def main():
    # ① NASDAQ 当天
    print("=== NASDAQ（当天，最详细）===")
    try:
        rows = fetch_nasdaq()
        p, n, sz = _merge_save("calendar_nasdaq.json", rows, "ts",
                               {"source": "api.nasdaq.com", "kind": "economic_calendar"})
        print("  %s → 累计 %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
        for r in rows[:3]:
            print("    %s | %-28s 实际 %-8s 预期 %-8s" % (
                r["country"][:8], r["title"][:28], r["actual"][:8], r["consensus"][:8]))
    except Exception as e:
        print("  FAIL:", str(e)[:80])

    # ② ForexFactory 本周
    print("=== ForexFactory（本周，含 impact）===")
    try:
        rows = fetch_ff()
        p, n, sz = _merge_save("calendar_ff.json", rows, "ts",
                               {"source": "faireconomy.media", "kind": "economic_calendar"})
        print("  %s → 累计 %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
        hi = [r for r in rows if r.get("impact") == "High"]
        print("    High impact: %d 条" % len(hi))
        for r in hi[:3]:
            print("      %s | %s" % (r["country"][:8], r["title"][:50]))
    except Exception as e:
        print("  FAIL:", str(e)[:80])

    # ③ FMP（有 key 才跑）
    if FMP_KEY:
        print("=== FMP（历史 %d 天）===" % 30)
        try:
            rows = fetch_fmp(30)
            p, n, sz = _merge_save("calendar_fmp.json", rows, "ts",
                                   {"source": "fmp", "kind": "economic_calendar"})
            print("  %s → 累计 %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
        except Exception as e:
            print("  FAIL:", str(e)[:80])
    else:
        print("=== FMP 跳过（未设 FMP_KEY）===")
        print("  注册免费 key: https://site.financialmodelingprep.com/developer/docs")
        print("  然后: set FMP_KEY=xxx 再跑（250 请求/天，支持历史区间）")


if __name__ == "__main__":
    main()
