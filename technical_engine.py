import numpy as np
import pandas as pd
import yfinance as yf
from config import ATR_SL_MULTIPLIER, ATR_TARGET_MULTIPLIER, CAPITAL_INR, MAX_RISK_PER_TRADE_PCT


def _download_ohlcv(ticker: str, period: str, interval: str) -> pd.DataFrame:
    df = yf.download(
        ticker,
        period=period,
        interval=interval,
        progress=False,
        auto_adjust=True,
        multi_level_index=False,
    )
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    volume = df["Volume"]

    # Trend: Exponential Moving Averages
    df["EMA20"] = close.ewm(span=20, adjust=False).mean()
    df["EMA50"] = close.ewm(span=50, adjust=False).mean()
    df["EMA200"] = close.ewm(span=200, adjust=False).mean()

    # Momentum: Wilder's RSI(14)
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["RSI14"] = 100 - (100 / (1 + rs))

    # Momentum: MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["MACD"] = ema12 - ema26
    df["MACD_Signal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    df["MACD_Hist"] = df["MACD"] - df["MACD_Signal"]

    # Volatility: Bollinger Bands (20, 2)
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["BB_Upper"] = sma20 + (2 * std20)
    df["BB_Lower"] = sma20 - (2 * std20)

    # Volatility: Average True Range (ATR 14) for Stop-Loss & Targets
    tr = pd.concat(
        [
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    df["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    # Volume Confirmation
    df["Vol_SMA20"] = volume.rolling(20).mean()
    df["Rel_Vol"] = volume / df["Vol_SMA20"].replace(0, np.nan)

    return df


def analyze_technicals(ticker: str) -> dict | None:
    daily = _download_ohlcv(ticker, period="1y", interval="1d")
    weekly = _download_ohlcv(ticker, period="2y", interval="1wk")

    if len(daily) < 60 or len(weekly) < 30:
        return None

    daily = compute_indicators(daily)
    weekly = compute_indicators(weekly)

    latest = daily.iloc[-1]
    prev = daily.iloc[-2]
    w_latest = weekly.iloc[-1]

    price = float(latest["Close"])
    atr = float(latest["ATR14"]) if pd.notna(latest["ATR14"]) else price * 0.02
    rsi = float(latest["RSI14"]) if pd.notna(latest["RSI14"]) else 50.0
    rel_vol = float(latest["Rel_Vol"]) if pd.notna(latest["Rel_Vol"]) else 1.0

    score = 0
    reasons = []

    # 1. Weekly Macro Trend Filter (Weight: +/- 25)
    weekly_bullish = bool(w_latest["Close"] > w_latest["EMA20"] and w_latest["EMA20"] > w_latest["EMA50"])
    weekly_bearish = bool(w_latest["Close"] < w_latest["EMA20"] and w_latest["EMA20"] < w_latest["EMA50"])
    if weekly_bullish:
        score += 25
        reasons.append("Weekly uptrend (Price > W-EMA20 > W-EMA50)")
    elif weekly_bearish:
        score -= 25
        reasons.append("Weekly downtrend (Price < W-EMA20 < W-EMA50)")

    # 2. Daily Moving Average Alignment (Weight: +/- 25)
    if price > latest["EMA20"] > latest["EMA50"]:
        score += 15
        reasons.append("Daily bullish EMA20/50 alignment")
    elif price < latest["EMA20"] < latest["EMA50"]:
        score -= 15
        reasons.append("Daily bearish EMA20/50 alignment")

    if pd.notna(latest["EMA200"]):
        if price > latest["EMA200"]:
            score += 10
            reasons.append("Above 200-day institutional trendline")
        else:
            score -= 10
            reasons.append("Below 200-day institutional trendline")

    # 3. MACD Momentum & Crossovers (Weight: +/- 20)
    if prev["MACD"] <= prev["MACD_Signal"] and latest["MACD"] > latest["MACD_Signal"]:
        score += 20
        reasons.append("Fresh bullish MACD crossover")
    elif prev["MACD"] >= prev["MACD_Signal"] and latest["MACD"] < latest["MACD_Signal"]:
        score -= 20
        reasons.append("Fresh bearish MACD crossover")
    elif latest["MACD_Hist"] > 0 and latest["MACD_Hist"] > prev["MACD_Hist"]:
        score += 10
        reasons.append("Expanding bullish MACD momentum")
    elif latest["MACD_Hist"] < 0 and latest["MACD_Hist"] < prev["MACD_Hist"]:
        score -= 10
        reasons.append("Accelerating bearish MACD momentum")

    # 4. RSI Mean Reversion & Strength (Weight: +/- 15)
    if rsi < 32:
        score += 15
        reasons.append(f"Oversold RSI ({rsi:.1f}) - reversal zone")
    elif 50 <= rsi <= 68:
        score += 8
        reasons.append(f"Healthy bullish RSI ({rsi:.1f})")
    elif rsi > 75:
        score -= 15
        reasons.append(f"Overbought RSI ({rsi:.1f}) - pullback risk")

    # 5. Bollinger Bands & Volume Confirmation (Weight: +/- 15)
    if price <= latest["BB_Lower"]:
        score += 10
        reasons.append("Touching lower Bollinger Band support")
    elif price >= latest["BB_Upper"] and rsi > 70:
        score -= 10
        reasons.append("Extended above upper Bollinger Band")

    if rel_vol >= 1.5:
        direction = 1 if latest["Close"] >= latest["Open"] else -1
        score += 10 * direction
        reasons.append(f"High volume surge ({rel_vol:.1f}x 20-day avg)")

    # Clamp score between -100 and +100
    score = max(-100, min(100, score))

    # Dynamic ATR-Based Risk Management & Position Sizing
    stop_loss_buy = round(price - (ATR_SL_MULTIPLIER * atr), 2)
    target_buy = round(price + (ATR_TARGET_MULTIPLIER * atr), 2)
    stop_loss_sell = round(price + (ATR_SL_MULTIPLIER * atr), 2)
    target_sell = round(price - (ATR_TARGET_MULTIPLIER * atr), 2)

    risk_per_share = max(abs(price - stop_loss_buy), 0.01)
    max_risk_inr = CAPITAL_INR * (MAX_RISK_PER_TRADE_PCT / 100.0)
    suggested_qty = int(min(max_risk_inr // risk_per_share, CAPITAL_INR // price))

    high_52w = float(daily["High"].max())
    low_52w = float(daily["Low"].min())

    return {
        "ticker": ticker,
        "date": str(daily.index[-1].date()),
        "price": round(price, 2),
        "change_pct": round(((price - float(prev["Close"])) / float(prev["Close"])) * 100, 2),
        "rsi14": round(rsi, 2),
        "atr14": round(atr, 2),
        "rel_vol": round(rel_vol, 2),
        "ema20": round(float(latest["EMA20"]), 2),
        "ema50": round(float(latest["EMA50"]), 2),
        "ema200": round(float(latest["EMA200"]), 2) if pd.notna(latest["EMA200"]) else None,
        "weekly_trend": "BULLISH" if weekly_bullish else ("BEARISH" if weekly_bearish else "SIDEWAYS"),
        "pct_from_52w_high": round(((price - high_52w) / high_52w) * 100, 2),
        "pct_from_52w_low": round(((price - low_52w) / low_52w) * 100, 2),
        "tech_score": score,
        "tech_reasons": reasons,
        "buy_plan": {
            "entry": round(price, 2),
            "stop_loss": stop_loss_buy,
            "target": target_buy,
            "suggested_qty": max(suggested_qty, 0),
        },
        "sell_plan": {
            "exit_or_short": round(price, 2),
            "stop_loss": stop_loss_sell,
            "target": target_sell,
        },
    }
