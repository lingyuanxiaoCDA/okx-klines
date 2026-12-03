# DATA_DICT — 数据字典

> 本仓库所有数据文件的字段语义、单位、时间范围、更新频率、已知限制。
> 最后更新：2026-12-04

---

## 一、K 线数据 `data/data_<symbol>_<period>.json`

| 字段 | 类型 | 单位 | 说明 |
|---|---|---|---|
| `symbol` | str | — | OKX 合约代码，如 `BTC-USDT-SWAP` |
| `period` | str | — | `1m` / `5m` / `15m` / `30m` / `1H` / `4H` / `1D` |
| `count` | int | 根 | 本文件内的 K 线根数 |
| `fetched_at` | str | UTC | 抓取时间 |
| `data[]` | array | — | K 线数组，**按时间升序** |
| `data[].ts` | int | ms | 开盘时间戳（毫秒，UTC）|
| `data[].time` | str | UTC | 开盘时间（可读格式）|
| `data[].open` | float | USDT | 开盘价 |
| `data[].high` | float | USDT | 最高价 |
| `data[].low` | float | USDT | 最低价 |
| `data[].close` | float | USDT | 收盘价 |
| `data[].vol` | float | 张 | 成交量（合约张数）|
| `data[].volCcy` | float | 币 | 成交量（币本位）|
| `data[].confirm` | str | — | `"1"`=已收盘；`"0"`=未收盘（末根）|

**时间范围**（目标根数）：1m/5m 各 10000 · 15m/30m/1H 各 5000 · 4H/1D 各 3000
**更新频率**：GitHub Actions 每 6 小时（cron 不可靠时 12-25h）+ push 触发
**已知限制**：`confirm="0"` 的末根 K 线会变动，做特征时建议剔除

---

## 二、情绪 / 衍生品数据 `data/sentiment_<type>_<symbol>.json`

### 2.1 资金费率 `sentiment_funding_<sym>.json`

| 字段 | 单位 | 说明 |
|---|---|---|
| `data[].ts` | ms | 结算时间戳（每 8 小时一次：00/08/16 UTC）|
| `data[].rate` | 小数 | 资金费率（如 `0.0001` = 0.01%）|
| `data[].nextRate` | 小数 | 下期预测费率 |

**读法**：正 = 多头付费给空头（多头拥挤）；负 = 空头付费（空头拥挤）
**极端值**：`|rate| > 0.001`（0.1%）通常是情绪极端，反转概率升高
**时间范围**：**约 3 个月**（OKX 只提供近期历史）← 硬限制
**更新**：每 6 小时

### 2.2 持仓量 `sentiment_oi_<sym>.json`

| 字段 | 单位 | 说明 |
|---|---|---|
| `data[].ts` | ms | 时间戳（日频）|
| `data[].oi` | 张 | 未平仓合约量 |
| `data[].vol` | 张 | 当日成交量 |

**读法**：OI 暴涨 + 价格横盘 = 变盘前兆；OI 与价格同向 = 趋势确认
**时间范围**：约 6 个月
**更新**：每日

### 2.3 长短期持仓比 `sentiment_ls_ratio_<sym>.json`

| 字段 | 说明 |
|---|---|
| `data[].ts` | 时间戳（小时频）|
| `data[].ratio` | 多空账户比（>1 = 多头账户多，<1 = 空头账户多）|

**读法**：散户多头拥挤（ratio 很高）+ 价格滞涨 = 危险信号（反向指标）
**时间范围**：约 1 个月
**更新**：每小时

### 2.4 恐惧贪婪指数 `sentiment_fng_market.json`

| 字段 | 说明 |
|---|---|
| `data[].ts` | 时间戳（秒）|
| `data[].value` | 0-100（0=极度恐惧，100=极度贪婪）|
| `data[].cls` | 分类文本（Extreme Fear / Fear / Neutral / Greed / Extreme Greed）|

**读法**：<20 极度恐惧（常是底部区域）/ >80 极度贪婪（常是顶部区域）
**时间范围**：**2018-02 至今（8.8 年完整）** ← 唯一有长历史的情绪指标
**来源**：alternative.me
**更新**：每日

---

## 三、数据质量与已知限制

| 数据 | 时间范围 | 缺口 | 备注 |
|---|---|---|---|
| K 线 1m | 目标 10000 根（≈7 天）| 交易所维护窗口 | `confirm=0` 剔除 |
| K 线 1D | 目标 3000 根（≈8 年）| 上市初期 | OKX 永续 2019 起 |
| **funding** | **仅 3 个月** | OKX 限制 | **做长历史模型时不可用** |
| **OI** | 仅 6 个月 | OKX 限制 | 同上 |
| **ls_ratio** | 仅 1 个月 | OKX 限制 | 只适合近期监控 |
| **fng** | 8.8 年完整 | 无 | 唯一可做长历史的情绪指标 |

**结论**：做**长历史（5+ 年）量化模型**时，情绪维度只能用 `fng`；
`funding/OI/ls_ratio` 只能用于**近 3 个月的实时监控或短周期模型**。

---

## 四、与 case_memory 的字段对应

`case_memory.npz` 的 49 特征中，`funding` 列对应本文 2.1 的 `rate`。
若要用 `fng` 做特征，需按时间对齐（`case_memory` 的 `ts` 是 8h 段索引：`ts×8h = 真实时间`）。

**⚠️ 已知缺陷**：`case_memory.npz` 的 `rel_btc` / `rel_btc12` 两列全为 0（构造 bug），
有效特征实际是 58 个。详见 `quant_model/features.py` 的常数检测输出。


---

## 五、全球信息数据（2026-12-04 新增，`fetch_news.py`）

### 5.1 crypto/宏观新闻 `news_crypto.json`

| 字段 | 说明 |
|---|---|
| `data[].ts` | 发布时间（ms）|
| `data[].title` / `desc` | 标题 / 摘要 |
| `data[].url` | 原文链接（去重键）|
| `data[].kw` | `crypto`（加密相关）/ `macro`（宏观/政策，可能传导）|

**来源**：cryptocurrency.cv RSS（20 条/次，多次跑累积）
**过滤**：关键词命中制（crypto 词表 + 宏观词表 Fed/CPI/tariff/SEC/ETF）
**局限**：免费源覆盖有限；社交情绪（Twitter/Reddit）**未覆盖**

### 5.2 OKX 交易所公告（最强短期 alpha）

| 文件 | 内容 |
|---|---|
| `news_okx_listing.json` | **上币公告**（60 条已采，含 TRUMP/MOODENG/ZAMA）|
| `news_okx_delisting.json` | 下架公告（10 条）|

**为什么最有价值**：上币公告 -> 现货买盘涌入 -> 价格数分钟到数小时内暴涨。
**这是纯 OHLCV 数据永远抓不到的信息**，也是事件驱动量化的核心 alpha 来源。

### 5.3 经济日历 `news_econ_calendar.json`

| 字段 | 说明 |
|---|---|
| `data[].ts` | 事件时间 |
| `data[].title` / `country` / `impact` | 事件 / 国家 / 影响级别（High/Medium/Low）|
| `data[].forecast` / `previous` | 预期值 / 前值 |

**来源**：ForexFactory（faireconomy.media 镜像）
**覆盖**：本周 77 条（非农/CPI/利率决议等）
**读法**：High impact 事件前 1-2 小时波动放大，事件后常出现方向性行情

### 5.4 仍未覆盖（诚实清单）

| 缺什么 | 难点 | 可能方案 |
|---|---|---|
| 社交情绪（Twitter/Reddit/Telegram）| API 收费/限流严格 | LunarCrush / Santiment 付费 API |
| 链上数据（巨鲸/交易所流入）| 免费源有限 | blockchain.com API（基础）/ Glassnode（付费）|
| 历史事件标注（2021-2026 大事）| 需人工或 LLM 标注 | 从新闻历史反推 + 人工确认 |
| GDELT 全球事件 | 限速 1 次/5 秒 | 单独脚本按需跑（政策/地缘）|


---

## 六、事件标记契约（`events.py`，2026-12-04 新增）

> 用户要求：「不要忘了对准时间戳加标记」

### 6.1 事件源（按可信度排序）

| 源 | 字段 | 精度 | 来源 |
|---|---|---|---|
| **官方上市时间** | `listTime` | ms | OKX `/public/instruments`（需 API）|
| **公告发布时间** | `pTime` → `ts` | ms | `news_okx_listing.json`（本地已有）|
| 首根 K 线时间 | `data[0].ts` | ms | 兜底（实际可交易时刻）|

### 6.2 标记列（`mark_events()` 输出）

| 列 | 类型 | 含义 |
|---|---|---|
| `is_event` | 0/1 | 该根 K 线是否命中事件 |
| `event_type` | str | `listing` / `delisting` / `econ` / `news` |
| `event_dir` | -1/0/+1 | 事件方向（利空/中性/利多）|
| `event_strength` | 1-3 | 强度（`launch`=3，`list`=2，新闻=1）|
| `hours_since` | float | 距最近过去事件的小时数（NaN=无）|
| `event_decay` | float | `exp(-h/24)` 影响衰减 |

### 6.3 三条纪律

1. **事件时间必须 <= K 线时间**（不能用未来事件标过去 → 防前视）
2. **同一根多事件取优先级最高**：`listing(4) > delisting(3) > econ(2) > news(1)`
3. **`hours_since` 只在窗口内有效**（默认 48h，超窗口设 NaN，避免远期污染）

### 6.4 初步验证（BTC 1D，22 事件 / 8 年）

```
事件类型      n    1d       3d        7d
listing      12  -0.69%   -0.93%    +2.35%
delisting     7  -0.53%   +3.22%    +5.92%   (86% 正)
econ          3  -5.11%  -14.65%    --       (100% 负)
全样本           +0.12%   +0.37%    +0.89%
```

**注意**：上表是标记在 **BTC** 上的市场层面影响；单币 alpha（如 TRUMP 上币 → TRUMP 自身涨幅）
需要该币自己的 K 线，属待验证项。

### 6.5 用法

```python
import json, pandas as pd, events as EV

d = json.load(open("data/data_btc_1D.json"))
df = pd.DataFrame(d["data"])
df["dt"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
df = df.set_index("dt").sort_index()

evs = EV.all_events()                    # 全部事件（listing/delisting/econ/news）
df2 = EV.mark_events(df, evs, window_hours=72, code="BTC")   # code 过滤该币相关
print(df2[df2["is_event"] == 1][["event_type", "event_dir", "hours_since"]])
```
