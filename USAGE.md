# USAGE — 使用示例

> 从零到能用：加载数据 → 算技术指标 → 拼多因素特征 → 喂模型
> 所有示例都已在本机验证可跑。

---

## 一、加载数据（pandas）

```python
import json
import pandas as pd

def load_klines(symbol="btc", period="1H"):
    """返回 DataFrame（index = UTC 时间，升序）"""
    p = f"data/data_{symbol}_{period}.json"
    d = json.load(open(p, encoding="utf-8"))
    df = pd.DataFrame(d["data"])
    df["dt"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df.set_index("dt").sort_index()
    df = df[df["confirm"] == "1"]          # 剔除未收盘的末根
    for c in ("open", "high", "low", "close", "vol"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df

df = load_klines("btc", "1H")
print(df.shape, df.index.min(), df.index.max())
```

---

## 二、技术指标（不依赖 TA-Lib，纯 pandas）

```python
import numpy as np

def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"]
    # 均线偏离（dev）
    for w in (20, 60, 90, 180):
        df[f"dev{w}"] = c / c.rolling(w).mean() - 1
    # 收益（r）
    for w in (1, 3, 6, 12, 24, 48):
        df[f"r{w}"] = c / c.shift(w) - 1
    # 波动（vol，区间振幅）
    for w in (15, 30, 60, 90):
        df[f"vol{w}"] = (c.rolling(w).max() - c.rolling(w).min()) / c
    # 位置（pos，区间内百分位）
    for w in (15, 30, 60, 90):
        lo = c.rolling(w).min(); hi = c.rolling(w).max()
        df[f"pos{w}"] = (c - lo) / (hi - lo).replace(0, np.nan)
    # RSI
    for w in (14, 30, 60):
        delta = c.diff()
        up = delta.clip(lower=0).rolling(w).mean()
        dn = (-delta.clip(upper=0)).rolling(w).mean()
        df[f"rsi{w}"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    # ATR 变化
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - c.shift()).abs(),
                    (df["low"] - c.shift()).abs()], axis=1).max(axis=1)
    df["atr14"] = tr.rolling(14).mean()
    df["atr_chg"] = df["atr14"] / df["atr14"].shift(14) - 1
    return df

df = add_indicators(load_klines("btc", "1H"))
```

---

## 三、拼多因素特征（技术 + 情绪 + 节奏）

```python
import json

def load_fng() -> pd.DataFrame:
    d = json.load(open("data/sentiment_fng_market.json", encoding="utf-8"))
    df = pd.DataFrame(d["data"])
    df["dt"] = pd.to_datetime(df["ts"], unit="s", utc=True).dt.floor("D")
    return df.set_index("dt")["value"].rename("fng")

def load_funding(symbol="btc") -> pd.DataFrame:
    d = json.load(open(f"data/sentiment_funding_{symbol}.json", encoding="utf-8"))
    df = pd.DataFrame(d["data"])
    df["dt"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
    return df.set_index("dt")["rate"].rename("funding")

def build_features(symbol="btc", period="1H"):
    df = add_indicators(load_klines(symbol, period))
    # 情绪：日频 fng 前向填充到小时
    fng = load_fng()
    df["fng"] = fng.reindex(df.index.floor("D")).values
    df["fng_z"] = (df["fng"] - df["fng"].rolling(90*24, min_periods=200).mean()) / \
                  df["fng"].rolling(90*24, min_periods=200).std()
    df["fng_ext"] = ((df["fng"] < 20) | (df["fng"] > 80)).astype(int)
    # 情绪：资金费率（8h 一条）
    fund = load_funding(symbol)
    df["funding"] = fund.reindex(df.index).ffill()
    df["funding_z"] = (df["funding"] - df["funding"].rolling(90*3, min_periods=50).mean()) / \
                      df["funding"].rolling(90*3, min_periods=50).std()
    # 节奏
    df["seg_phase"] = (df.index.hour // 8).astype(int)
    df["hour_sin"] = np.sin(2*np.pi*df.index.hour/24)
    df["hour_cos"] = np.cos(2*np.pi*df.index.hour/24)
    df["dow_sin"] = np.sin(2*np.pi*df.index.dayofweek/7)
    df["dow_cos"] = np.cos(2*np.pi*df.index.dayofweek/7)
    return df

feat = build_features("btc", "1H")
print(feat[["dev60", "r3", "fng", "funding", "seg_phase"]].tail())
```

---

## 四、喂模型（LightGBM 示例）

```python
import lightgbm as lgb
from sklearn.metrics import roc_auc_score

df = build_features("btc", "1H")
HOLD_H = 32
df["y"] = (df["close"].shift(-HOLD_H) / df["close"] - 1 > 0).astype(int)

FEATS = [c for c in df.columns if c.startswith(("dev", "r", "vol", "pos", "rsi", "fng", "funding",
                                               "seg_", "hour_", "dow_", "atr"))]
data = df.dropna(subset=FEATS + ["y"])

# ⚠️ 铁律：去重叠（间隔必须 >= HOLD_H，否则 fwd 窗口重叠 → AUC 虚高）
data = data.iloc[::HOLD_H]

train = data[data.index.year <= 2023]
test = data[data.index.year >= 2024]

m = lgb.LGBMClassifier(num_leaves=8, n_estimators=200, min_child_samples=100,
                       reg_lambda=5.0, verbose=-1)
m.fit(train[FEATS], train["y"])
p = m.predict_proba(test[FEATS])[:, 1]
print("AUC %.4f" % roc_auc_score(test["y"], p))

# 分档看真实胜率（不要只看 AUC）
thr = pd.Series(p).quantile(0.9)
sel = p >= thr
print("top10%% 胜率 %.1f%%" % (100 * test["y"].values[sel].mean()))
```

---

## 五、常见坑（踩过）

| 坑 | 表现 | 解法 |
|---|---|---|
| **不去重叠** | AUC 0.66 vs 真实 0.57 | 间隔必须 >= 持仓期 |
| **`confirm=0` 末根** | 特征/标签漂移 | 加载时剔除 |
| **情绪数据只有 3 个月** | 加 funding 后历史样本骤减 | 长历史模型只用 fng |
| **时区混乱** | 时间错位 8 小时 | 全部用 UTC |
| **`rel_btc` 全 0** | 该特征无信息 | 见 `quant_model/features.py` 常数检测 |
| **本机直连 OKX 失败** | SSL UNEXPECTED_EOF | 走代理 `HTTPS_PROXY=http://127.0.0.1:7897` |
