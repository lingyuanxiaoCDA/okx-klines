# -*- coding: utf-8 -*-
"""events_global.py — 全球事件分析框架（2026-12-04）

用户要求：「是全球事件分析不是单项」

八类全球事件（覆盖影响 BTC/ETH 定价的所有维度）：
  ① geo        地缘政治（战争/制裁/台海/中东/军演）
  ② macro      宏观（美联储/CPI/非农/关税/日元套息）
  ③ regulatory 监管（SEC/法案/ETF/禁令/交易所合规）
  ④ quantum    密码学/量子（Willow/IBM/算法突破/抗量子）
  ⑤ security   安全（黑客/被盗/漏洞/双花）
  ⑥ tech       技术（协议升级/分叉/扩容）
  ⑦ market     市场结构（交易所暴雷/清算瀑布/巨鲸）
  ⑧ natural    自然/灾害（矿场断电/地震/极端天气）

事件 schema：
  {date, type, sub, dir(-1/0/1), strength(1-3), scope(global/crypto/coin), title, detail, src}

量化方法：
  事件 ts → K线索引（searchsorted，不前视）→ 各 horizon 收益 → 与基线对照
"""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone

OUT = r'E:/blackroom/okx-klines/data/global_events.json'

# 类别元数据
CATEGORIES = {
    "geo": {"name": "地缘政治", "examples": "战争/制裁/台海/中东/军演",
            "expected": "风险资产下跌（避险）"},
    "macro": {"name": "宏观", "examples": "美联储/CPI/非农/关税/日元套息",
              "expected": "流动性变化，与美元/利率反向"},
    "regulatory": {"name": "监管", "examples": "SEC/法案/ETF/禁令",
                   "expected": "方向不定（ETF=利好，禁令=利空）"},
    "quantum": {"name": "密码学/量子", "examples": "Willow/IBM/算法突破",
                "expected": "利空（威胁 ECDSA）"},
    "security": {"name": "安全", "examples": "黑客/被盗/漏洞/双花",
                 "expected": "短期利空，影响被攻击链"}, 
    "tech": {"name": "技术", "examples": "升级/分叉/扩容/L2",
             "expected": "中性偏多（取决于升级质量）"},
    "market": {"name": "市场结构", "examples": "交易所暴雷/清算/巨鲸转账",
               "expected": "强利空（流动性冲击）"},
    "natural": {"name": "自然/灾害", "examples": "矿场断电/地震/极端天气",
                "expected": "局部利好（算力下降→难度调整）"},
}

# ── 全球事件库（2021-2026，逐条可追溯）──
EVENTS = [
    # 2021
    {"date": "2021-05-19", "type": "regulatory", "sub": "中国挖矿禁令", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "中国全面禁止挖矿与交易", "detail": "BTC 从 4.3万 跌至 3万（-30%）",
     "src": "国务院金融委"},
    {"date": "2021-11-10", "type": "market", "sub": "BTC 历史新高", "dir": 1, "strength": 2,
     "scope": "crypto", "title": "BTC 创 69,000 历史新高", "detail": "牛市顶部，随后 1 年熊市",
     "src": "市场"},

    # 2022
    {"date": "2022-05-09", "type": "market", "sub": "LUNA/UST 崩盘", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "Terra LUNA/UST 归零", "detail": "400亿美元蒸发，BTC 3万→2.9万后继续跌",
     "src": "Terra"},
    {"date": "2022-11-08", "type": "market", "sub": "FTX 破产", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "FTX 交易所破产", "detail": "BTC 2.1万→1.6万（-24%）",
     "src": "FTX"},

    # 2023
    {"date": "2023-03-10", "type": "macro", "sub": "SVB 银行危机", "dir": 1, "strength": 2,
     "scope": "global", "title": "硅谷银行倒闭（避险资金流入 BTC）", "detail": "BTC 2万→2.8万（+40%，3周）",
     "src": "FDIC"},
    {"date": "2023-06-05", "type": "regulatory", "sub": "SEC 起诉币安", "dir": -1, "strength": 2,
     "scope": "crypto", "title": "SEC 起诉 Binance/Coinbase", "detail": "BTC 短期 -5%",
     "src": "SEC"},

    # 2024
    {"date": "2024-01-10", "type": "regulatory", "sub": "BTC 现货 ETF 获批", "dir": 1, "strength": 3,
     "scope": "crypto", "title": "SEC 批准 11 只 BTC 现货 ETF", "detail": "BTC 4.6万→7.3万（3个月 +59%）",
     "src": "SEC"},
    {"date": "2024-04-20", "type": "tech", "sub": "BTC 第四次减半", "dir": 0, "strength": 2,
     "scope": "crypto", "title": "BTC 减半（区块奖励 6.25→3.125）", "detail": "供给冲击，6个月后创新高",
     "src": "Bitcoin"},
    {"date": "2024-08-05", "type": "macro", "sub": "日元套息交易崩盘", "dir": -1, "strength": 3,
     "scope": "global", "title": "日元套息平仓引发全球抛售", "detail": "BTC 6.2万→5万（-19%，2天）",
     "src": "BOJ"},
    {"date": "2024-12-06", "type": "quantum", "sub": "谷歌 Willow", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "谷歌 Willow 量子芯片发布", "detail": "BTC 10万→9.4万（-6%），山寨 -20%",
     "src": "Google"},

    # 2025
    {"date": "2025-01-08", "type": "quantum", "sub": "黄仁勋量子20年论", "dir": 1, "strength": 2,
     "scope": "crypto", "title": "黄仁勋：量子实用还需 20 年", "detail": "量子股崩 36-45%，对 BTC 间接利好",
     "src": "CES 2025"},
    {"date": "2025-01-20", "type": "regulatory", "sub": "特朗普就职", "dir": 1, "strength": 3,
     "scope": "crypto", "title": "特朗普就职（亲加密）", "detail": "BTC 创 10.9 万新高",
     "src": "White House"},
    {"date": "2025-02-21", "type": "security", "sub": "Bybit 被盗", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "Bybit 被盗 15 亿美元（史上最大）", "detail": "ETH 相关，市场恐慌",
     "src": "Bybit"},
    {"date": "2025-03-07", "type": "regulatory", "sub": "战略比特币储备", "dir": 1, "strength": 2,
     "scope": "crypto", "title": "美国战略比特币储备行政令", "detail": "政府持币，长期利好",
     "src": "White House"},
    {"date": "2025-08-15", "type": "quantum", "sub": "IBM 量子超算计划", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "IBM 公布量子超算发展计划", "detail": "BTC 从 12.4万 两周跌 13%",
     "src": "IBM"},
    {"date": "2025-10-10", "type": "market", "sub": "史上最大爆仓", "dir": -1, "strength": 3,
     "scope": "crypto", "title": "单日 191 亿美元爆仓", "detail": "BTC 大幅回撤，杠杆清洗",
     "src": "Coinglass"},
    {"date": "2025-11-20", "type": "quantum", "sub": "Vitalik 量子警告", "dir": -1, "strength": 2,
     "scope": "crypto", "title": "Vitalik：20% 概率 2030 前量子威胁", "detail": "ETH 抗量子升级须 2028 前",
     "src": "DevConnect"},

    # 2026（需持续补充）
    {"date": "2026-01-15", "type": "macro", "sub": "2026 首次 FOMC", "dir": 0, "strength": 2,
     "scope": "global", "title": "（占位）2026 FOMC 会议", "detail": "待补实际日期与结果",
     "src": "TBD"},
]

NOTES = {
    "purpose": "全球事件分析（用户 2026-12-04：'是全球事件分析不是单项'）",
    "method": "每条事件 date/type/dir/strength → 对齐 K线 → 各 horizon 收益 → 与基线对照",
    "caveat": [
        "事件日期为公开报道日，与实际影响日可能差 1 天",
        "strength 是主观分级（3=重大冲击，2=中等，1=轻微）",
        "2026 年事件需持续补充（当前只有占位）",
        "标 scope 标签：global(全市场)/crypto(加密整体)/coin(单币)",
    ],
    "categories": CATEGORIES,
}


def load() -> list:
    if not os.path.exists(OUT):
        return EVENTS
    d = json.load(open(OUT, encoding='utf-8'))
    return d.get('events') or EVENTS


def save():
    out = {"n": len(EVENTS), "events": EVENTS, "notes": NOTES}
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return OUT


def summary(events=None) -> dict:
    from collections import Counter
    evs = events or load()
    by_type = Counter(e['type'] for e in evs)
    by_dir = Counter('bull' if e['dir'] > 0 else ('bear' if e['dir'] < 0 else 'neutral') for e in evs)
    return {"total": len(evs), "by_type": dict(by_type), "by_dir": dict(by_dir),
            "range": [evs[0]['date'], evs[-1]['date']] if evs else None}


if __name__ == '__main__':
    p = save()
    print('全球事件库:', p)
    s = summary()
    print(json.dumps(s, ensure_ascii=False, indent=1))
    print()
    print('=== 八类事件覆盖 ===')
    for k, v in CATEGORIES.items():
        n = s['by_type'].get(k, 0)
        print('  %-10s %-8s n=%-2d | %s' % (k, v['name'], n, v['expected']))
    print()
    print('=== 时间线（按日期）===')
    for e in sorted(EVENTS, key=lambda x: x['date']):
        d = {1: '+', 0: '=', -1: '-'}[e['dir']]
        print('  %s [%s%s%d] %-28s %s' % (e['date'], e['type'][:6], d, e['strength'],
                                          e['sub'][:26], e['detail'][:40]))
