# -*- coding: utf-8 -*-
"""event_study_global.py — 全球事件按【类型】分组的量化验证

用户要求：「是全球事件分析不是单项」
方法：
  ① 按 type 分组（8 类）
  ② 每组算 BTC/ETH 在各 horizon 的收益
  ③ 组内再按 dir（利多/利空）拆
  ④ 与全样本基线对照
数据：axis_3y（2023-10 .. 2026-09），只能覆盖 2024+ 的事件
"""
from __future__ import annotations
import json
import sys
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from collections import defaultdict

DATA = r'E:/blackroom/data/axis_3y'
sys.path.insert(0, r'E:/blackroom/okx-klines')
import events_global as EG

SYMS = ['BTC', 'ETH']
HORIZONS = [(12, '1h'), (48, '4h'), (288, '24h'), (864, '3d'), (2016, '7d')]


def load(sym):
    df = pd.read_csv(f'{DATA}/{sym}_5m.csv')
    df['dt'] = pd.to_datetime(df['ts'], utc=True)
    df = df.set_index('dt').sort_index()
    df['close'] = pd.to_numeric(df['close'], errors='coerce')
    return df


def baseline(sym='BTC'):
    df = load(sym)
    c = df['close'].values
    out = {}
    for h, tag in HORIZONS:
        if len(c) > h:
            r = (c[h:] / c[:-h] - 1) * 100
            out[tag] = {'mean': round(float(r.mean()), 4), 'pos': round(float((r > 0).mean()), 3)}
    return out


def main():
    evs = EG.load()
    print('全球事件 %d 个 | 数据 2023-10..2026-09' % len(evs))
    print()

    # 按币加载
    data = {}
    for sym in SYMS:
        df = load(sym)
        ts_ms = np.array([int(t.timestamp() * 1000) for t in df.index])
        data[sym] = (ts_ms, df['close'].values, df.index)

    b = baseline('BTC')
    print('基线（BTC 全样本）: ' + ' | '.join('%s %+.3f%%' % (t, b[t]['mean']) for t in
                                            ['1h', '4h', '24h', '3d', '7d'] if t in b))
    print()

    # 按类型分组
    by_type = defaultdict(list)
    skipped = 0
    for e in evs:
        ets = int(datetime.strptime(e['date'], '%Y-%m-%d')
                  .replace(tzinfo=timezone.utc).timestamp() * 1000)
        rec = {'event': e, 'rets': {}}
        ok = False
        for sym in SYMS:
            ts_ms, close, idx = data[sym]
            if ets < ts_ms[0] or ets > ts_ms[-1]:
                continue
            i0 = int(np.searchsorted(ts_ms, ets, side='left'))
            if i0 >= len(close) - 2100:
                continue
            base_px = close[i0]
            if not base_px or base_px <= 0:
                continue
            rec['rets'][sym] = {}
            for h, tag in HORIZONS:
                if i0 + h < len(close):
                    rec['rets'][sym][tag] = (close[i0 + h] / base_px - 1) * 100
            ok = True
        if ok:
            by_type[e['type']].append(rec)
        else:
            skipped += 1

    print('覆盖 %d/%d 事件（%d 个在数据范围外）' % (len(evs) - skipped, len(evs), skipped))
    print()

    # 分组输出
    results = {}
    for tp in ('regulatory', 'quantum', 'market', 'macro', 'security', 'tech'):
        recs = by_type.get(tp, [])
        if not recs:
            print('=== %-10s 无样本 ===' % tp)
            continue
        name = EG.CATEGORIES[tp]['name']
        print('=== %s（%s）n=%d ===' % (tp, name, len(recs)))
        row = {}
        for h, tag in HORIZONS:
            vals = [r['rets']['BTC'][tag] for r in recs if tag in r['rets'].get('BTC', {})]
            if not vals:
                continue
            m = float(np.mean(vals))
            ex = m - b.get(tag, {}).get('mean', 0)
            row[tag] = {'n': len(vals), 'mean': round(m, 2), 'excess': round(ex, 2),
                        'pos': round(float(np.mean([v > 0 for v in vals])), 2)}
            print('  %-4s n=%d 均值 %+7.2f%% 超额 %+7.2fpp 正比例 %.0f%%' % (
                tag, len(vals), m, ex, 100 * row[tag]['pos']))
        results[tp] = row
        # 事件明细
        for r in recs:
            e = r['event']
            bt = r['rets'].get('BTC', {})
            print('    %s %-14s 1h %+6.2f%% | 24h %+6.2f%% | 7d %+6.2f%%' % (
                e['date'], e['sub'][:14],
                bt.get('1h', float('nan')), bt.get('24h', float('nan')), bt.get('7d', float('nan'))))
        print()

    # 按 dir 汇总（所有类型）
    print('=== 全类型：利空 vs 利多（BTC）===')
    for d, lb in ((-1, '利空'), (1, '利多'), (0, '中性')):
        recs = [r for rs in by_type.values() for r in rs if r['event']['dir'] == d]
        if not recs:
            continue
        parts = []
        for h, tag in HORIZONS:
            vals = [r['rets']['BTC'][tag] for r in recs if tag in r['rets'].get('BTC', {})]
            if vals:
                parts.append('%s %+.2f%%' % (tag, np.mean(vals)))
        print('  %s n=%2d | %s' % (lb, len(recs), ' | '.join(parts)))

    out = {'baseline': b, 'by_type': results,
           'coverage': {'total': len(evs), 'covered': len(evs) - skipped, 'skipped': skipped},
           'generated_at': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}
    p = r'E:/blackroom/okx-klines/data/event_study_global.json'
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print()
    print('已存:', p)


if __name__ == '__main__':
    main()
