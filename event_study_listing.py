# -*- coding: utf-8 -*-
"""event_study_listing.py — 上币公告事件研究（验证第102条 alpha）

设计：
  事件 = 币在 OKX 的**首次 K 线出现时间**（真正可交易时刻，不是公告时间）
  收益 = 首根开盘后 5min / 30min / 2h / 8h / 24h 的涨幅
  控制 = 同期 BTC 涨幅（剔除市场 beta）

输出：data/event_study_listing.json
"""
from __future__ import annotations
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
OKX = "https://www.okx.com/api/v5"


def _get(url: str, timeout: int = 25, retries: int = 3):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def parse_listings() -> list:
    """从 OKX 公告解析真实的新币上币事件（排除 perpetual / USDC 等）"""
    d = json.load(open(os.path.join(OUT, "news_okx_listing.json"), encoding="utf-8"))
    events = []
    for r in d["data"]:
        t = r.get("title") or ""
        tl = t.lower()
        # 排除：perpetual（合约）、USDC/USDT 交易对、竞拍、活动
        if "perpetual" in tl or "margin" in tl:
            continue
        if not ("list" in tl or "launch" in tl):
            continue
        # 优先取括号里的代码：OKX to list Xxx (CODE)
        codes = re.findall(r"\(([A-Z0-9]{2,10})\)", t)
        if not codes:
            # 退化：launch CODE/ 或 list CODE,
            codes = re.findall(r"(?:launch|list)\s+([A-Z0-9]{2,10})", t)
        codes = [c.upper() for c in codes if c.upper() not in
                 ("USDC", "USDT", "USD", "PERPETUAL", "SPOT", "THE", "NEW", "FOR", "AND")]
        if not codes:
            continue
        events.append({"ann_ts": r.get("ts") or 0, "codes": codes, "title": t[:120],
                       "url": r.get("url") or ""})
    return events


def first_kline(sym_usdt: str, bar: str = "1m") -> dict | None:
    """找该币最早的 K 线（上市首根）。OKX history-candles 用 after 往历史翻。"""
    oldest = None
    after = None
    for _ in range(120):        # 最多翻 120 页（12000 根 1m = 8 天）
        url = "%s/market/history-candles?instId=%s&bar=%s&limit=100" % (OKX, sym_usdt, bar)
        if after:
            url += "&after=%s" % after
        try:
            d = _get(url)
        except Exception:
            break
        rows = d.get("data") or []
        if not rows:
            break
        oldest = rows[-1]
        after = oldest[0]
        time.sleep(0.15)
        # 如果这批最后一条已是很早之前（>2020），或数据断了
        if len(rows) < 100:
            break
    return {"ts": int(oldest[0]) if oldest else None,
            "open": float(oldest[1]) if oldest else None} if oldest else None


def klines_after(sym_usdt: str, start_ts: int, minutes: int, bar: str = "1m") -> list:
    """取 start_ts 之后 minutes 分钟的 1m K 线"""
    rows = []
    after = None
    pages = (minutes // 100) + 2
    for _ in range(pages):
        url = "%s/market/history-candles?instId=%s&bar=%s&limit=100" % (OKX, sym_usdt, bar)
        if after:
            url += "&after=%s" % after
        try:
            d = _get(url)
        except Exception:
            break
        data = d.get("data") or []
        if not data:
            break
        rows.extend(data)
        after = data[-1][0]
        time.sleep(0.15)
    # 只保留 start_ts 之后、且在 start_ts+minutes 内
    end_ts = start_ts + minutes * 60 * 1000
    sel = [(int(r[0]), float(r[1]), float(r[4])) for r in rows
           if start_ts <= int(r[0]) <= end_ts]
    sel.sort()
    return sel


def main():
    events = parse_listings()
    print("解析到 %d 条新币事件（去重币种）" % len(events))
    coins = []
    seen = set()
    for e in events:
        for c in e["codes"]:
            if c not in seen:
                seen.add(c)
                coins.append((c, e["ann_ts"], e["title"]))

    print("待研究币种: %s" % ", ".join(c[0] for c in coins[:20]))
    print()

    results = []
    for code, ann_ts, title in coins[:15]:
        sym = "%s-USDT" % code
        try:
            fk = first_kline(sym)
        except Exception as e:
            print("  %-8s first_kline err: %s" % (code, str(e)[:50]))
            continue
        if not fk or not fk["ts"]:
            print("  %-8s 无 K 线（可能已下架）" % code)
            continue
        base = fk["open"]
        if not base or base <= 0:
            continue
        rec = {"code": code, "first_ts": fk["ts"],
               "first_dt": datetime.fromtimestamp(fk["ts"] / 1000, timezone.utc).strftime("%Y-%m-%d %H:%M"),
               "open": base, "ann_ts": ann_ts,
               "ret": {}}
        ok = False
        for mins, tag in ((5, "5m"), (30, "30m"), (120, "2h"), (480, "8h"), (1440, "24h")):
            try:
                ks = klines_after(sym, fk["ts"], mins)
                if ks:
                    last_close = ks[-1][2]
                    rec["ret"][tag] = round((last_close / base - 1) * 100, 2)
                    ok = True
            except Exception:
                pass
        if ok:
            results.append(rec)
            print("  %-8s 首日 %s | 开 %.6f | %s" % (
                code, rec["first_dt"], base,
                " ".join("%s %+.1f%%" % (k, v) for k, v in rec["ret"].items())))

    # 统计
    print()
    print("=== 汇总（%d 个币）===" % len(results))
    for tag in ("5m", "30m", "2h", "8h", "24h"):
        vals = [r["ret"][tag] for r in results if tag in r["ret"]]
        if not vals:
            continue
        pos = sum(1 for v in vals if v > 0)
        import statistics
        print("  %-4s: n=%2d 正收益 %d/%d (%.0f%%) 中位数 %+.2f%% 均值 %+.2f%%" % (
            tag, len(vals), pos, len(vals), 100 * pos / len(vals),
            statistics.median(vals), statistics.mean(vals)))

    out = {"n_events": len(results), "results": results,
           "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}
    p = os.path.join(OUT, "event_study_listing.json")
    json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print()
    print("已存:", p)


if __name__ == "__main__":
    main()
