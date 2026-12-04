# -*- coding: utf-8 -*-
"""event_study_dragon.py — 龙头(BTC/ETH) vs 山寨(DOGE/SOL/LINK) 的事件反应差异

用户方向：「BTC 受密码学影响下跌等相关事件分析，龙头不要山寨」
验证假设：
  H1 量子利空事件 → BTC/ETH 跌得少，山寨跌得多（龙头抗跌）
  H2 利多事件（ETF/降息）→ 龙头涨得稳，山寨涨得猛但回撤大
数据：axis_3y（2023-10 .. 2026-09，5m）
"""
from __future__ import annotations
import json
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

DATA = r'E:/blackroom/data/axis_3y'
EVFILE = r'E:/blackroom/okx-klines/data/crypto_events.json'
DRAGONS = ['BTC', 'ETH']
ALTS = ['SOL', 'DOGE', 'LINK']
# 5m 根数：1h=12, 4h=48, 24h=288, 3d=864, 7d=2016
HORIZONS = [(12, '1h'), (48, '4h'), (288, '24h'), (864, '3d'), (2016, '7d')]


def load(sym: str) -> pd.DataFrame:
    df = pd.read_csv(f'{DATA}/{sym}_5m.csv')
    df['dt'] = pd.to_datetime(df['ts'], utc=True)
    df = df.set_index('dt').sort_index()
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    return df


def reactions(events: list, label: str, syms: list) -> dict:
    """算每个 sym 在每个事件后的收益"""
    print('=== %s ===' % label)
    out = {}
    for sym in syms:
        try:
            df = load(sym)
        except Exception as e:
            print('  %s load fail' % sym)
            continue
        ts_ms = np.array([int(t.timestamp() * 1000) for t in df.index])
        close = df['close'].values
        per_event = []
        for e in events:
            ets = int(datetime.strptime(e['date'], '%Y-%m-%d')
                      .replace(tzinfo=timezone.utc).timestamp() * 1000)
            if ets < ts_ms[0] or ets > ts_ms[-1]:
                continue
            i0 = int(np.searchsorted(ts_ms, ets, side='left'))
            if i0 >= len(close) - 2500:
                continue
            base = close[i0]
            if not base or base <= 0:
                continue
            rec = {'event': e['title'][:30], 'date': e['date'], 'dir': e['dir']}
            for h, tag in HORIZONS:
                if i0 + h < len(close):
                    rec[tag] = (close[i0 + h] / base - 1) * 100
            per_event.append(rec)
        if not per_event:
            print('  %s: 无样本（数据范围外）' % sym)
            continue
        out[sym] = per_event
        # 汇总
        parts = []
        for h, tag in HORIZONS:
            vals = [r[tag] for r in per_event if tag in r]
            if vals:
                parts.append('%s %+.2f%%' % (tag, np.mean(vals)))
        print('  %-5s n=%2d | %s' % (sym, len(per_event), ' | '.join(parts)))
    return out


def main():
    d = json.load(open(EVFILE, encoding='utf-8'))
    evs = d['events']

    # 只保留有方向的（dir != 0）且有实际 data 的
    bearish = [e for e in evs if e['dir'] == -1]
    bullish = [e for e in evs if e['dir'] == 1]

    print('利空事件 %d 个 | 利多事件 %d 个' % (len(bearish), len(bullish)))
    print('数据范围: 2023-10-01 .. 2026-09-30（5m）')
    print()

    r1 = reactions(bearish, '利空事件（量子/黑客/监管收紧）', DRAGONS + ALTS)
    print()
    r2 = reactions(bullish, '利多事件（ETF/降息/储备）', DRAGONS + ALTS)
    print()

    # 龙头 vs 山寨 对比（利空事件）
    print('=== 利空事件：龙头 vs 山寨（同事件同期）===')
    print('  %-6s %10s %10s %10s' % ('周期', '龙头均值', '山寨均值', '差异(龙头-山寨)'))
    for h, tag in HORIZONS:
        dg = [r[tag] for s in DRAGONS if s in r1 for r in r1[s] if tag in r]
        al = [r[tag] for s in ALTS if s in r1 for r in r1[s] if tag in r]
        if dg and al:
            print('  %-6s %+9.2f%% %+9.2f%% %+10.2f pp' % (
                tag, np.mean(dg), np.mean(al), np.mean(dg) - np.mean(al)))

    print()
    print('=== 利多事件：龙头 vs 山寨 ===')
    print('  %-6s %10s %10s %10s' % ('周期', '龙头均值', '山寨均值', '差异'))
    for h, tag in HORIZONS:
        dg = [r[tag] for s in DRAGONS if s in r2 for r in r2[s] if tag in r]
        al = [r[tag] for s in ALTS if s in r2 for r in r2[s] if tag in r]
        if dg and al:
            print('  %-6s %+9.2f%% %+9.2f%% %+10.2f pp' % (
                tag, np.mean(dg), np.mean(al), np.mean(dg) - np.mean(al)))

    out = {'bearish': {k: v for k, v in r1.items()},
           'bullish': {k: v for k, v in r2.items()},
           'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
    p = r'E:/blackroom/okx-klines/data/event_study_dragon.json'
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print()
    print('已存:', p)


if __name__ == '__main__':
    main()
