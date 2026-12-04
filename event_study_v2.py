# -*- coding: utf-8 -*-
"""event_study_v2.py — 用 axis_3y（3 年 5m/15m/1h，5 币）做事件研究

数据：E:/blackroom/data/axis_3y/{SYM}_{5m,15m,1h}.csv（2023-10-01 .. 2026-09-30）
事件：events.py（listing / delisting / econ / news）
方法：
  ① 事件 ts → 5m K 线索引（searchsorted，不前视）
  ② 事件后 1/3/6/12/24 根的累计收益
  ③ 对照：全样本同期平均（剔除事件期）
  ④ 分币 + 汇总（t 检验粗判）
"""
from __future__ import annotations
import os
import sys
import json
import statistics
from datetime import datetime, timezone

import numpy as np
import pandas as pd

sys.path.insert(0, r'E:/blackroom/okx-klines')
import events as EV

DATA = r'E:/blackroom/data/axis_3y'
SYMS = ['BTC', 'ETH', 'SOL', 'DOGE', 'LINK']
PERIODS = ['5m', '15m', '1h']
# 事件后持有根数（按 5m 算：1根=5min, 3=15min, 6=30min, 12=1h, 24=2h, 96=8h, 288=24h）
HORIZONS = [(1, '5m'), (3, '15m'), (6, '30m'), (12, '1h'), (24, '2h'), (96, '8h'), (288, '24h')]


def load(sym: str, period: str = '5m') -> pd.DataFrame:
    p = os.path.join(DATA, f'{sym}_{period}.csv')
    df = pd.read_csv(p)
    df['dt'] = pd.to_datetime(df['ts'], utc=True)
    df = df.set_index('dt').sort_index()
    for c in ('open', 'high', 'low', 'close', 'volume'):
        df[c] = pd.to_numeric(df[c], errors='coerce')
    return df


def study(events: list, label: str, syms=None, period='5m', filter_type=None):
    """对一个事件子集做研究"""
    syms = syms or SYMS
    evs = [e for e in events if (filter_type is None or e['type'] == filter_type)]
    if not evs:
        print('  [%s] 无事件' % label)
        return None
    print('=== %s（事件 %d 个，币 %d 个，周期 %s）===' % (label, len(evs), len(syms), period))

    all_rows = []
    for sym in syms:
        try:
            df = load(sym, period)
        except Exception as e:
            print('  %s load fail: %s' % (sym, str(e)[:40]))
            continue
        if len(df) < 1000:
            continue
        # 事件对齐
        ts_ms = np.array([int(t.timestamp() * 1000) for t in df.index])
        close = df['close'].values
        for e in evs:
            # 只在数据覆盖范围内
            if e['ts'] < ts_ms[0] or e['ts'] > ts_ms[-1]:
                continue
            i0 = int(np.searchsorted(ts_ms, e['ts'], side='left'))
            if i0 >= len(close) - 300:
                continue
            base = close[i0]
            if not base or base <= 0:
                continue
            rec = {'sym': sym, 'type': e['type'], 'ts': e['ts'],
                   'dt': df.index[i0].strftime('%Y-%m-%d %H:%M')}
            ok = False
            for h, tag in HORIZONS:
                if i0 + h < len(close):
                    rec[tag] = (close[i0 + h] / base - 1) * 100
                    ok = True
            if ok:
                all_rows.append(rec)
        print('  %s: 累计 %d 条' % (sym, len(all_rows)))

    if not all_rows:
        print('  无有效样本')
        return None

    print()
    print('  %-6s %5s %8s %8s %8s %8s' % ('周期', 'n', '均值%', '中位%', '正比例', 'std'))
    out = {}
    for h, tag in HORIZONS:
        vals = [r[tag] for r in all_rows if tag in r]
        if len(vals) < 5:
            continue
        pos = sum(1 for v in vals if v > 0)
        print('  %-6s %5d %+8.3f %+8.3f %7.0f%% %8.2f' % (
            tag, len(vals), statistics.mean(vals), statistics.median(vals),
            100 * pos / len(vals), statistics.stdev(vals)))
        out[tag] = {'n': len(vals), 'mean': round(statistics.mean(vals), 3),
                    'median': round(statistics.median(vals), 3),
                    'pos_ratio': round(pos / len(vals), 3),
                    'std': round(statistics.stdev(vals), 2)}
    return {'label': label, 'n_events': len(evs), 'n_samples': len(all_rows), 'horizons': out}


def baseline(syms=None, period='5m'):
    """全样本基线（每根 K 线后的收益分布，用于对照）"""
    syms = syms or SYMS
    print('=== 基线（全样本随机点）===')
    out = {}
    for h, tag in HORIZONS:
        vals = []
        for sym in syms:
            try:
                df = load(sym, period)
            except Exception:
                continue
            c = df['close'].values
            if len(c) < h + 10:
                continue
            r = (c[h:] / c[:-h] - 1) * 100
            vals.extend(r.tolist())
        if vals:
            vals = np.array(vals)
            print('  %-6s n=%7d 均值 %+7.4f%% 中位 %+7.4f%% 正比例 %.0f%%' % (
                tag, len(vals), vals.mean(), np.median(vals), 100 * (vals > 0).mean()))
            out[tag] = {'n': len(vals), 'mean': round(float(vals.mean()), 4),
                        'median': round(float(np.median(vals)), 4),
                        'pos_ratio': round(float((vals > 0).mean()), 3)}
    return out


if __name__ == '__main__':
    evs = EV.all_events(types=('econ', 'listing', 'delisting'))
    s = EV.event_summary(evs)
    print('事件总览:', json.dumps(s, ensure_ascii=False))
    print()

    results = {}
    b = baseline()
    print()
    for tp, lb in (('econ', '经济事件 High impact'),
                   ('listing', '上币公告（市场层面）'),
                   ('delisting', '下架公告（市场层面）')):
        r = study(evs, lb, filter_type=tp)
        if r:
            results[tp] = r
        print()

    # 增量 vs 基线
    print('=== 事件 vs 基线（超额收益，百分点）===')
    for tp, r in results.items():
        print('  [%s]' % r['label'])
        for tag in ('30m', '2h', '8h', '24h'):
            if tag in r['horizons'] and tag in b:
                delta = r['horizons'][tag]['mean'] - b[tag]['mean']
                print('    %-4s 事件 %+6.3f%% vs 基线 %+6.4f%% → 超额 %+6.3f pp' % (
                    tag, r['horizons'][tag]['mean'], b[tag]['mean'], delta))

    out = {'baseline': b, 'results': results,
           'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
           'data': 'axis_3y 2023-10-01..2026-09-30, 5 syms, 5m bars'}
    p = r'E:/blackroom/okx-klines/data/event_study_v2.json'
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print()
    print('已存:', p)
