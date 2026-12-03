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
