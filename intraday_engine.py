import numpy as np
import pandas as pd
import yfinance as yf
from config import CAPITAL_INR, MAX_RISK_PER_TRADE_PCT


def _to_ist(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert("Asia/Kolkata")
    else:
        df.index = df.index.tz_convert("Asia/Kolkata")
    return df


def get_nifty_regime() -> dict:
    """Checks NIFTY 50 intraday trend to prevent buying into a broad market crash."""
    df = yf.download("^NSEI", period="5d", interval="15m", progress=False, multi_level_index=False)
    if df is None or df.empty or len(df) < 25:
        return {"regime": "NEUTRAL", "change_pct": 0.0}

    df = _to_ist(df.dropna(subset=["Close"]))
    df["EMA21"] = df["Close"].ewm(span=21, adjust=False).mean()
    latest_date = df.index[-1].date()
    today = df[df.index.date == latest_date]
    if today.empty:
        return {"regime": "NEUTRAL", "change_pct": 0.0}

    open_price = float(today.iloc[0]["Open"])
    last_price = float(today.iloc[-1]["Close"])
    ema21 = float(today.iloc[-1]["EMA21"])
    chg = round(((last_price - open_price) / open_price) * 100, 2)

    if last_price > ema21 and chg > -0.25:
        regime = "BULLISH"
    elif last_price < ema21 and chg < 0.25:
        regime = "BEARISH"
    else:
        regime = "NEUTRAL"

    return {"regime": regime, "change_pct": chg, "nifty_price": round(last_price, 2)}


def _evaluate_single_stock(ticker: str, df: pd.DataFrame, nifty_regime: str) -> dict | None:
    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    if len(df) < 30:
        return None

    df = _to_ist(df)
    close = df["Close"]
    high = df["High"]
    low = df["Low"]
    vol = df["Volume"]

    # Price & liquidity floor (avoids penny stocks & circuit traps)
    last_price = float(close.iloc[-1])
    if last_price < 100 or last_price > CAPITAL_INR:
        return None

    # Intraday EMAs, RSI(14), ATR(14), Relative Volume
    df["EMA9"] = close.ewm(span=9, adjust=False).mean()
    df["EMA21"] = close.ewm(span=21, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    df["RSI14"] = 100 - (100 / (1 + (gain / loss.replace(0, np.nan))))

    tr = pd.concat([high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()], axis=1).max(axis=1)
    df["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    df["Vol_Avg20"] = vol.rolling(20).mean()

    # Isolate latest trading session for exact session VWAP & Opening Range (first 15m candle)
    latest_date = df.index[-1].date()
    session = df[df.index.date == latest_date].copy()
    if len(session) < 2:
        return None

    tp = (session["High"] + session["Low"] + session["Close"]) / 3.0
    cum_vol = session["Volume"].cumsum().replace(0, np.nan)
    session["VWAP"] = (tp * session["Volume"]).cumsum() / cum_vol

    orb_high = float(session.iloc[0]["High"])
    orb_low = float(session.iloc[0]["Low"])
    session_open = float(session.iloc[0]["Open"])

    curr = session.iloc[-1]
    prev = session.iloc[-2]
    vwap = float(curr["VWAP"]) if pd.notna(curr["VWAP"]) else last_price
    rsi = float(curr["RSI14"]) if pd.notna(curr["RSI14"]) else 50.0
    atr = float(curr["ATR14"]) if pd.notna(curr["ATR14"]) else last_price * 0.008
    vol_avg = float(curr["Vol_Avg20"]) if pd.notna(curr["Vol_Avg20"]) and curr["Vol_Avg20"] > 0 else 1.0
    rel_vol = float(curr["Volume"]) / vol_avg
    day_chg_pct = ((last_price - session_open) / session_open) * 100

    # Avoid chasing stocks already up/down > 4.5% (high reversal trap risk)
    if abs(day_chg_pct) > 4.5:
        return None

    signal = None
    score = 0
    reasons = []

    # --- INTRADAY BUY CONFLUENCE ---
    if (
        nifty_regime != "BEARISH"
        and last_price > vwap
        and curr["EMA9"] > curr["EMA21"]
        and last_price > orb_high
        and 55 <= rsi <= 72
        and rel_vol >= 1.5
    ):
        signal = "INTRADAY BUY"
        score = 60
        reasons.extend(["Above VWAP", "EMA9 > EMA21", "ORB High Breakout", f"Vol {rel_vol:.1f}x"])
        if prev["Close"] <= orb_high:
            score += 20
            reasons.append("Fresh breakout candle")
        if rel_vol >= 2.2:
            score += 15

        stop_loss = round(max(vwap - (0.3 * atr), last_price - (1.5 * atr)), 2)
        risk = max(last_price - stop_loss, last_price * 0.004)
        target_1 = round(last_price + (1.5 * risk), 2)
        target_2 = round(last_price + (2.5 * risk), 2)

    # --- INTRADAY SELL / SHORT CONFLUENCE ---
    elif (
        nifty_regime != "BULLISH"
        and last_price < vwap
        and curr["EMA9"] < curr["EMA21"]
        and last_price < orb_low
        and 28 <= rsi <= 45
        and rel_vol >= 1.5
    ):
        signal = "INTRADAY SELL"
        score = 60
        reasons.extend(["Below VWAP", "EMA9 < EMA21", "ORB Low Breakdown", f"Vol {rel_vol:.1f}x"])
        if prev["Close"] >= orb_low:
            score += 20
            reasons.append("Fresh breakdown candle")
        if rel_vol >= 2.2:
            score += 15

        stop_loss = round(min(vwap + (0.3 * atr), last_price + (1.5 * atr)), 2)
        risk = max(stop_loss - last_price, last_price * 0.004)
        target_1 = round(last_price - (1.5 * risk), 2)
        target_2 = round(last_price - (2.5 * risk), 2)

    if not signal:
        return None

    # Strict 1%–2% Capital Protection Sizing (Kite Equity MIS = up to 5x margin, but NEVER over-leverage!)
    max_loss_inr = CAPITAL_INR * (MAX_RISK_PER_TRADE_PCT / 100.0)
    safe_qty = int(min(max_loss_inr // risk, CAPITAL_INR // last_price))
    if safe_qty < 1:
        safe_qty = 1

    return {
        "ticker": ticker.replace(".NS", ""),
        "yf_ticker": ticker,
        "signal": signal,
        "score": score,
        "price": round(last_price, 2),
        "day_chg_pct": round(day_chg_pct, 2),
        "vwap": round(vwap, 2),
        "rsi": round(rsi, 1),
        "rel_vol": round(rel_vol, 2),
        "entry": round(last_price, 2),
        "stop_loss": stop_loss,
        "target_1": target_1,
        "target_2": target_2,
        "risk_per_share": round(risk, 2),
        "safe_qty": safe_qty,
        "max_risk_inr": round(safe_qty * risk, 2),
        "reasons": reasons,
        "candle_time": session.index[-1].strftime("%Y-%m-%d %H:%M IST"),
    }


def scan_market_intraday(tickers: list[str], top_n: int = 5) -> tuple[dict, list[dict]]:
    nifty = get_nifty_regime()
    results = []
    chunk_size = 50

    for i in range(0, len(tickers), chunk_size):
        batch = tickers[i : i + chunk_size]
        data = yf.download(
            batch,
            period="5d",
            interval="15m",
            group_by="ticker",
            progress=False,
            threads=True,
        )
        if data is None or data.empty:
            continue

        for t in batch:
            try:
                stock_df = data[t] if isinstance(data.columns, pd.MultiIndex) else data
                res = _evaluate_single_stock(t, stock_df, nifty["regime"])
                if res:
                    results.append(res)
            except Exception:
                continue

    results.sort(key=lambda x: (x["score"], x["rel_vol"]), reverse=True)
    return nifty, results[:top_n]
