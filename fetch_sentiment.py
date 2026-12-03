# -*- coding: utf-8 -*-
"""fetch_sentiment.py — 情绪/衍生数据采集（2026-12-04 新增）

扩充 okx-klines 的能力面：从"只有 K 线"到"K线 + 情绪 + 衍生品指标"

采集四类（全部免费公开接口）：
  1. funding rate history  —— 资金费率（正=多头拥挤/负=空头拥挤，最直接情绪代理）
  2. open interest         —— 持仓量（OI 暴涨+价格横盘=变盘前兆）
  3. long-short ratio      —— 长短期持仓比（散户 vs 大户方向）
  4. fear & greed index    —— 恐惧贪婪指数（alternative.me，0-100，极端值常反转）

输出：data/sentiment_<type>_<symbol>.json（与 K 线同目录，同格式风格）

用法：
  python fetch_sentiment.py              # 全量
  python fetch_sentiment.py --type funding
"""
from __future__ import annotations
import argparse
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone

OKX = "https://www.okx.com/api/v5"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

SYMBOLS = ["BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "DOGE-USDT-SWAP", "LINK-USDT-SWAP"]


def _get(url: str, timeout: int = 30, retries: int = 3):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8"))
            if str(d.get("code")) not in ("0", "None"):
                raise RuntimeError("OKX %s: %s" % (d.get("code"), d.get("msg")))
            return d
        except Exception as e:
            if i == retries - 1:
                raise
            time.sleep(2 * (i + 1))


def fetch_funding(symbol: str, pages: int = 30) -> dict:
    """资金费率历史：OKX /public/funding-rate-history（8h 一条，单页 100）
    after = 更早（和 K 线一致）
    """
    rows, seen = [], set()
    after = None
    for p in range(pages):
        url = "%s/public/funding-rate-history?instId=%s&limit=100" % (OKX, symbol)
        if after:
            url += "&after=%s" % after
        try:
            d = _get(url)
        except Exception as e:
            print("    page %d fail: %s" % (p, str(e)[:60]))
            break
        data = d.get("data") or []
        if not data:
            break
        new = 0
        for it in data:
            ts = it.get("fundingTime")
            if ts in seen:
                continue
            seen.add(ts)
            rows.append({"ts": int(ts), "rate": float(it.get("fundingRate") or 0),
                         "nextRate": float(it.get("nextFundingRate") or 0)})
            new += 1
        if new == 0:
            break
        after = data[-1].get("fundingTime")
        time.sleep(0.2)
        if len(data) < 100:
            break
    rows.sort(key=lambda x: x["ts"])
    return {"symbol": symbol, "type": "funding", "count": len(rows), "data": rows,
            "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}


def fetch_oi(symbol: str) -> dict:
    """持仓量（合约面值 + 币数），OKX /rubik/stat/contracts/open-interest-volume（日频）"""
    url = "%s/rubik/stat/contracts/open-interest-volume?ccy=%s&period=1D" % (
        OKX, symbol.split("-")[0])
    try:
        d = _get(url)
    except Exception as e:
        return {"symbol": symbol, "type": "oi", "error": str(e)[:100], "data": []}
    rows = []
    for it in (d.get("data") or []):
        try:
            rows.append({"ts": int(it[0]), "oi": float(it[1]), "vol": float(it[2])})
        except Exception:
            continue
    rows.sort(key=lambda x: x["ts"])
    return {"symbol": symbol, "type": "oi", "count": len(rows), "data": rows,
            "note": "OKX 仅保留近期（约 3 个月）", "fetched_at":
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}


def fetch_ls_ratio(symbol: str) -> dict:
    """长短期持仓比（多空账户比），OKX /rubik/stat/contracts/long-short-account-ratio"""
    url = "%s/rubik/stat/contracts/long-short-account-ratio?ccy=%s&period=1H" % (
        OKX, symbol.split("-")[0])
    try:
        d = _get(url)
    except Exception as e:
        return {"symbol": symbol, "type": "ls_ratio", "error": str(e)[:100], "data": []}
    rows = []
    for it in (d.get("data") or []):
        try:
            rows.append({"ts": int(it[0]), "ratio": float(it[1])})
        except Exception:
            continue
    rows.sort(key=lambda x: x["ts"])
    return {"symbol": symbol, "type": "ls_ratio", "count": len(rows), "data": rows,
            "note": "OKX 仅保留近期", "fetched_at":
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}


def fetch_fng(limit: int = 0) -> dict:
    """恐惧贪婪指数（全历史，alternative.me）"""
    url = "https://api.alternative.me/fng/?limit=%d&format=json" % limit
    d = _get(url, timeout=40)
    rows = []
    for it in (d.get("data") or []):
        try:
            rows.append({"ts": int(it["timestamp"]), "value": int(it["value"]),
                         "cls": it.get("value_classification", "")})
        except Exception:
            continue
    rows.sort(key=lambda x: x["ts"])
    return {"symbol": "MARKET", "type": "fng", "count": len(rows), "data": rows,
            "source": "alternative.me", "fetched_at":
            datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}


def save(obj: dict, tag: str):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    fn = "sentiment_%s_%s.json" % (obj["type"], tag)
    p = os.path.join(OUTPUT_DIR, fn)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    return p, os.path.getsize(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--type", default="all",
                    choices=["all", "funding", "oi", "ls", "fng"])
    a = ap.parse_args()
    t0 = time.time()
    total = 0

    if a.type in ("all", "fng"):
        print("=== fear & greed (MARKET) ===")
        try:
            o = fetch_fng(0)
            p, sz = save(o, "market")
            print("  %-40s count=%-5d %.1fKB" % (os.path.basename(p), o["count"], sz / 1024))
            total += 1
        except Exception as e:
            print("  FAIL:", str(e)[:80])

    for sym in SYMBOLS:
        tag = sym.split("-")[0].lower()
        if a.type in ("all", "funding"):
            print("=== funding %s ===" % sym)
            try:
                o = fetch_funding(sym)
                p, sz = save(o, tag)
                print("  %-40s count=%-5d %.1fKB" % (os.path.basename(p), o["count"], sz / 1024))
                total += 1
            except Exception as e:
                print("  FAIL:", str(e)[:80])
        if a.type in ("all", "oi"):
            print("=== oi %s ===" % sym)
            try:
                o = fetch_oi(sym)
                if o.get("error"):
                    print("  SKIP:", o["error"])
                else:
                    p, sz = save(o, tag)
                    print("  %-40s count=%-5d %.1fKB" % (os.path.basename(p), o["count"], sz / 1024))
                    total += 1
            except Exception as e:
                print("  FAIL:", str(e)[:80])
        if a.type in ("all", "ls"):
            print("=== ls_ratio %s ===" % sym)
            try:
                o = fetch_ls_ratio(sym)
                if o.get("error"):
                    print("  SKIP:", o["error"])
                else:
                    p, sz = save(o, tag)
                    print("  %-40s count=%-5d %.1fKB" % (os.path.basename(p), o["count"], sz / 1024))
                    total += 1
            except Exception as e:
                print("  FAIL:", str(e)[:80])

    print("\nTotal: %d files in %.1fs" % (total, time.time() - t0))


if __name__ == "__main__":
    main()
