# OKX K-line Data (GitHub Actions)

Auto-fetch OKX perpetual swap K-line data via GitHub Actions.

## Symbols
BTC-USDT-SWAP, ETH-USDT-SWAP, SOL-USDT-SWAP, DOGE-USDT-SWAP, LINK-USDT-SWAP

## Periods
1m, 5m, 15m, 30m, 1H, 4H, 1D

## Schedule
Every 6 hours via GitHub Actions cron.

## Data Format
JSON files in `data/` directory:
```json
{
  "symbol": "BTC-USDT-SWAP",
  "period": "1H",
  "count": 30000,
  "fetched_at": "2026-07-27 16:00:00 UTC",
  "data": [
    {"ts": 1620000000000, "time": "2021-05-03 00:00:00", "open": 56000.5, "high": 56100.0, "low": 55900.0, "close": 56050.0, "vol": 1234.5, "volCcy": 5678.9, "confirm": "1"}
  ]
}
```

## Local Pull
```bash
git pull origin main
# Data files in data/
```


---

## 情绪 / 衍生品数据（2026-12-04 新增）

除 K 线外，`fetch_sentiment.py` 采集四类情绪指标（全部免费公开接口）：

| 数据 | 文件 | 频率 | 时间范围 | 读法 |
|---|---|---|---|---|
| 资金费率 | `sentiment_funding_<sym>.json` | 8h | 约 3 个月 | 正=多头拥挤 / 负=空头拥挤 |
| 持仓量 | `sentiment_oi_<sym>.json` | 日 | 约 6 个月 | OI 暴涨+横盘=变盘前兆 |
| 长短期持仓比 | `sentiment_ls_ratio_<sym>.json` | 小时 | 约 1 个月 | 散户多头拥挤=反向信号 |
| **恐惧贪婪指数** | `sentiment_fng_market.json` | 日 | **2018 至今（8.8 年）** | <20 底部区 / >80 顶部区 |

```bash
python fetch_sentiment.py              # 全量（16 文件，约 10 秒）
python fetch_sentiment.py --type fng   # 只抓恐惧贪婪
```

**硬限制**：OKX 只提供约 3 个月的 funding/OI 历史，长历史量化模型只能用 `fng`。

## 文档

- **[DATA_DICT.md](DATA_DICT.md)** — 所有字段的语义/单位/时间范围/已知限制
- **[USAGE.md](USAGE.md)** — 从加载数据到喂模型的完整示例（含 6 个踩过的坑）

## 目录结构

```
okx-klines/
├── fetch_klines.py       # K 线抓取（5 币 × 7 周期）
├── fetch_sentiment.py    # 情绪抓取（funding/OI/长短期比/fng）
├── data/
│   ├── data_<sym>_<period>.json       # K 线
│   └── sentiment_<type>_<sym>.json    # 情绪
├── DATA_DICT.md          # 数据字典
├── USAGE.md              # 使用示例
└── .github/workflows/    # Actions（每 6h + push 触发）
```

## 全球信息（2026-12-04 新增）

```bash
python fetch_news.py            # 新闻 + OKX 公告 + 经济日历
```

| 数据 | 文件 | 说明 |
|---|---|---|
| 新闻 | `news_crypto.json` | cryptocurrency.cv RSS，关键词过滤（crypto/macro）|
| **上币公告** | `news_okx_listing.json` | **最强短期 alpha**（60 条，含 TRUMP/MOODENG）|
| 下架公告 | `news_okx_delisting.json` | 10 条 |
| 经济日历 | `news_econ_calendar.json` | ForexFactory 本周 77 条（非农/CPI/利率）|

**未覆盖**：社交情绪（Twitter/Reddit）、链上数据、历史事件标注 —— 详见 [DATA_DICT.md](DATA_DICT.md) 第五节。
