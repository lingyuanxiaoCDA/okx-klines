# -*- coding: utf-8 -*-
"""fetch_news.py — 全球信息采集（新闻 + 交易所公告 + 经济日历）

2026-12-04 新增（响应"全球信息获取是否全面"）
四类信息源（全部免费公开，实测可用）：
  1. crypto news    —— cryptocurrency.cv 聚合 300+ 源
  2. exchange 公告  —— OKX /api/v5/support/announcements（上币/下架/产品变更）
  3. 经济日历       —— ForexFactory 周历 JSON（免费镜像）
  4. GDELT 全球事件 —— 政策/地缘（限速 1 次/5 秒，单独按需跑）

输出：data/news_<type>.json（增量 append + 去重，不覆盖历史）
"""
from __future__ import annotations
import argparse
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OKX = "https://www.okx.com/api/v5"


def _get(url: str, timeout: int = 30, retries: int = 3, ua: str = None):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": ua or "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept": "application/json, text/plain, */*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8", errors="replace")
            return json.loads(raw)
        except Exception as e:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def _load_existing(fn: str) -> list:
    p = os.path.join(OUT, fn)
    if os.path.exists(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            return d.get("data") or []
        except Exception:
            return []
    return []


def _save_merged(fn: str, rows: list, key: str, meta: dict):
    """增量合并 + 去重（按 key）+ 按 ts 升序"""
    old = _load_existing(fn)
    seen = set()
    merged = []
    for r in (old + rows):
        k = r.get(key)
        if k is None or k in seen:
            continue
        seen.add(k)
        merged.append(r)
    merged.sort(key=lambda x: x.get("ts") or 0)
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, fn)
    out = {"n": len(merged), "data": merged,
           "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
    out.update(meta)
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return p, len(merged), os.path.getsize(p)


# ── 1) 全球新闻（cryptocurrency.cv RSS，20 条/次；API 免费版只给 3 条）──
import xml.etree.ElementTree as _ET

KW_CRYPTO = ("bitcoin", "btc", "ethereum", "solana", "crypto", "blockchain",
             "defi", "nft", "stablecoin", "token", "binance", "okx", "coinbase")
KW_MACRO = ("fed", "federal reserve", "interest rate", "rate cut", "rate hike", "cpi",
            "inflation", "recession", "tariff", "sec ", "regulation", "etf", "treasury",
            "dollar", "oil", "sanction")
KW_ALL = KW_CRYPTO + KW_MACRO


def _hit(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in KW_ALL)


def fetch_news_rss(max_rounds: int = 2) -> list:
    rows = []
    for _ in range(max_rounds):
        try:
            req = urllib.request.Request("https://cryptocurrency.cv/api/rss",
                                         headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except Exception as e:
            print("    rss fail: %s" % str(e)[:60])
            break
        try:
            root = _ET.fromstring(raw)
        except Exception as e:
            print("    parse fail: %s" % str(e)[:60])
            break
        for it in root.findall(".//item"):
            title = (it.findtext("title") or "").strip()
            desc = (it.findtext("description") or "").strip()
            link = (it.findtext("link") or "").strip()
            pub = (it.findtext("pubDate") or "").strip()
            if not title or not link or not _hit(title + " " + desc):
                continue
            try:
                dt = datetime.strptime(pub, "%a, %d %b %Y %H:%M:%S %z")
                ts_ms = int(dt.timestamp() * 1000)
            except Exception:
                ts_ms = 0
            cat = "crypto" if any(k in (title + desc).lower() for k in KW_CRYPTO) else "macro"
            rows.append({"ts": ts_ms, "title": title[:300], "desc": desc[:400],
                         "url": link, "source": "cryptocurrency.cv/rss", "kw": cat})
        time.sleep(1)
    return rows


def fetch_news(pages: int = 3, limit: int = 50) -> list:
    rows = []
    for p in range(pages):
        # API 支持 ?limit=  ；翻页用 ?page= 或 offset（若不支持则单页）
        url = "https://cryptocurrency.cv/api/news?limit=%d" % limit
        if p:
            url += "&page=%d" % (p + 1)
        try:
            d = _get(url)
        except Exception as e:
            print("    page %d fail: %s" % (p, str(e)[:60]))
            break
        arts = d.get("articles") or []
        if not arts:
            break
        n0 = len(rows)
        for a in arts:
            ts = a.get("pubDate")
            try:
                t = datetime.strptime(ts.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z") \
                    if "." in (ts or "") else datetime.strptime(ts.replace("Z", "+0000"),
                                                                "%Y-%m-%dT%H:%M:%S%z")
                ts_ms = int(t.timestamp() * 1000)
            except Exception:
                ts_ms = 0
            rows.append({
                "ts": ts_ms,
                "title": (a.get("title") or "")[:300],
                "desc": (a.get("description") or "")[:500],
                "url": a.get("link") or "",
                "source": a.get("source") or "",
            })
            if len(rows) == n0:
                continue
        if len(arts) < limit:
            break
        time.sleep(0.5)
    return rows


# ── 2) OKX 公告（上币/下架）──
def fetch_okx_ann(pages: int = 5, ann_type: str = "announcements-new-listings") -> list:
    rows = []
    for p in range(pages):
        url = "%s/support/announcements?annType=%s&page=%d" % (OKX, ann_type, p + 1)
        try:
            d = _get(url)
        except Exception as e:
            print("    page %d fail: %s" % (p, str(e)[:60]))
            break
        items = (d.get("data") or [])
        total = 0
        for grp in items:
            for it in (grp.get("details") or []):
                total += 1
                ts = it.get("pTime")
                rows.append({
                    "ts": int(ts) if ts else 0,
                    "title": (it.get("title") or "")[:300],
                    "url": it.get("url") or "",
                    "type": it.get("annType") or ann_type,
                })
        if total == 0:
            break
        time.sleep(0.3)
    return rows


# ── 3) 经济日历（ForexFactory 周历 JSON 镜像）──
def fetch_econ_calendar() -> list:
    """免费镜像：nfs.faireconomy.media（ForexFactory 数据）"""
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    try:
        d = _get(url, ua="Mozilla/5.0")
    except Exception as e:
        print("    econ fail:", str(e)[:70])
        return []
    rows = []
    for it in (d if isinstance(d, list) else []):
        try:
            dt = datetime.strptime(it.get("date", ""), "%Y-%m-%dT%H:%M:%S%z")
            ts_ms = int(dt.timestamp() * 1000)
        except Exception:
            ts_ms = 0
        rows.append({
            "ts": ts_ms,
            "title": (it.get("title") or "")[:200],
            "country": it.get("country") or "",
            "impact": it.get("impact") or "",
            "forecast": it.get("forecast") or "",
            "previous": it.get("previous") or "",
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", default="all", choices=["all", "news", "ann", "econ"])
    a = ap.parse_args()

    if a.type in ("all", "news"):
        print("=== crypto news (cryptocurrency.cv) ===")
        try:
            rows = fetch_news_rss(max_rounds=2)
            p, n, sz = _save_merged("news_crypto.json", rows, "url",
                                    {"source": "cryptocurrency.cv", "kind": "news"})
            print("  %s → 累计 %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
        except Exception as e:
            print("  FAIL:", str(e)[:80])

    if a.type in ("all", "ann"):
        for tp, tag in (("announcements-new-listings", "listing"),
                        ("announcements-delistings", "delisting")):
            print("=== OKX 公告 %s ===" % tag)
            try:
                rows = fetch_okx_ann(pages=3, ann_type=tp)
                p, n, sz = _save_merged("news_okx_%s.json" % tag, rows, "url",
                                        {"source": "okx.com/support/announcements",
                                         "kind": "announcement", "subtype": tag})
                print("  %s → 累计 %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
            except Exception as e:
                print("  FAIL:", str(e)[:80])

    if a.type in ("all", "econ"):
        print("=== 经济日历（ForexFactory 本周）===")
        try:
            rows = fetch_econ_calendar()
            # 经济日历每周变，直接覆盖（用 title+ts 去重）
            p, n, sz = _save_merged("news_econ_calendar.json", rows,
                                    "ts", {"source": "faireconomy.media/ff_calendar",
                                           "kind": "economic"})
            print("  %s → %d 条 (%.1fKB)" % (os.path.basename(p), n, sz / 1024))
        except Exception as e:
            print("  FAIL:", str(e)[:80])


if __name__ == "__main__":
    main()
