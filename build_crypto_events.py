# -*- coding: utf-8 -*-
"""crypto_events.json — 龙头（BTC/ETH）相关的【密码学/量子/宏观/监管】事件库

2026-12-04 立 · 用户纠正方向：「BTC 受密码学影响下跌等相关事件分析，龙头不要山寨」

数据来源：公开新闻报道（WebSearch 验证），时间精确到日
原则：
  ① 只收【能影响龙头定价】的事件：量子/密码学、监管、宏观、重大技术
  ② 不收山寨币事件（上币/下架/meme）—— 用户明确"不要山寨"
  ③ direction: -1 利空 / +1 利多 / 0 中性；strength 1-3
"""
import json

EVENTS = [
    # ── 密码学 / 量子计算（用户指定的核心方向）──
    {"date": "2024-12-06", "type": "quantum", "dir": -1, "strength": 3,
     "title": "谷歌 Willow 量子芯片发布（5分钟完成超算10^25年任务）",
     "detail": "BTC 10万→9.4万(-6%)，山寨普跌20%；市场担忧ECDSA被Shor算法破解",
     "src": "Google Blog / Foresight News / Chosun"},
    {"date": "2025-01-08", "type": "quantum", "dir": 1, "strength": 2,
     "title": "黄仁勋：量子计算实用还需20年（CES 2025）",
     "detail": "量子股崩36-45%；对BTC是间接利好（威胁推迟）",
     "src": "Fortune China"},
    {"date": "2025-08-15", "type": "quantum", "dir": -1, "strength": 3,
     "title": "IBM 公布量子超算发展计划",
     "detail": "BTC 从12.4万高点两周跌13%",
     "src": "Chosun (2025-09-28 报道回溯)"},
    {"date": "2025-11-20", "type": "quantum", "dir": -1, "strength": 2,
     "title": "Vitalik 警告：20%概率2030前出现威胁密码学的量子计算机",
     "detail": "DevConnect 演讲，称ETH抗量子升级须2028前完成",
     "src": "虎嗅 / Metaculus 引用"},
    {"date": "2026-01-15", "type": "quantum", "dir": 0, "strength": 1,
     "title": "（待补）2026年量子进展事件",
     "detail": "占位：需从新闻历史补",
     "src": "TBD"},

    # ── 监管 / 政策（对龙头影响最大）──
    {"date": "2024-01-10", "type": "regulatory", "dir": 1, "strength": 3,
     "title": "SEC 批准 BTC 现货 ETF",
     "detail": "历史性利好，BTC 4.6万→7.3万（3个月）",
     "src": "SEC"},
    {"date": "2024-04-20", "type": "supply", "dir": 0, "strength": 2,
     "title": "BTC 第四次减半",
     "detail": "供给冲击，历史规律减半后6-12月上涨",
     "src": "Bitcoin"},
    {"date": "2025-01-20", "type": "regulatory", "dir": 1, "strength": 3,
     "title": "特朗普就职（亲加密政策预期）",
     "detail": "BTC 创历史新高 10.9万",
     "src": "公开新闻"},
    {"date": "2025-03-07", "type": "regulatory", "dir": 1, "strength": 2,
     "title": "美国战略比特币储备行政令",
     "detail": "政府持币，长期利好",
     "src": "White House"},

    # ── 宏观（美联储/CPI，影响所有风险资产）──
    {"date": "2024-09-18", "type": "macro", "dir": 1, "strength": 2,
     "title": "美联储首次降息 50bp",
     "detail": "风险资产普涨",
     "src": "FOMC"},
    {"date": "2025-09-17", "type": "macro", "dir": 1, "strength": 2,
     "title": "美联储降息 25bp（预期内）",
     "detail": "（示例，需按实际 FOMC 日历补全）",
     "src": "FOMC"},

    # ── 重大技术 / 安全事件 ──
    {"date": "2025-02-21", "type": "security", "dir": -1, "strength": 3,
     "title": "Bybit 被盗 15 亿美元（史上最大黑客事件）",
     "detail": "ETH 相关，市场恐慌，BTC 短期下跌",
     "src": "公开新闻"},
]

NOTES = {
    "principle": "只收能影响龙头(BTC/ETH)定价的事件；不收山寨币事件",
    "type_meaning": {
        "quantum": "量子/密码学突破（用户指定核心方向）",
        "regulatory": "监管/政策（ETF/储备/法案）",
        "macro": "美联储/CPI/非农",
        "supply": "减半/供给冲击",
        "security": "黑客/漏洞/协议安全事故",
        "tech": "重大技术升级（如ETH升级）",
    },
    "caveat": "部分事件时间需二次核实（新闻发布日 vs 事件发生日可能差1天）；标 strength=1 的为占位待补",
}

if __name__ == '__main__':
    p = r'E:/blackroom/okx-klines/data/crypto_events.json'
    out = {"n": len(EVENTS), "events": EVENTS, "notes": NOTES}
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('事件库已写:', p, '| 事件数:', len(EVENTS))
    from collections import Counter
    print('类型分布:', dict(Counter(e['type'] for e in EVENTS)))
    print()
    for e in EVENTS:
        print('  %s [%-10s %+d/%d] %s' % (e['date'], e['type'], e['dir'], e['strength'], e['title'][:50]))
