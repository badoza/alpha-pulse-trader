import pandas as pd
from config import ATR_SL_MULTIPLIER, ATR_TARGET_MULTIPLIER, WATCHLIST
from technical_engine import _download_ohlcv, compute_indicators

SLIPPAGE_AND_FEES = 0.0015  # 0.15% round-trip costs (brokerage + STT + charges)


def backtest_ticker(ticker: str) -> dict | None:
    df = _download_ohlcv(ticker, period="2y", interval="1d")
    if len(df) < 220:
        return None
    df = compute_indicators(df)

    trades = []
    in_pos = False
    entry = sl = target = 0.0

    for i in range(200, len(df)):
        row = df.iloc[i]
        prev = df.iloc[i - 1]

        if not in_pos:
            bullish_setup = (
                row["Close"] > row["EMA20"] > row["EMA50"]
                and row["Close"] > row["EMA200"]
                and prev["MACD"] <= prev["MACD_Signal"]
                and row["MACD"] > row["MACD_Signal"]
                and 40 <= row["RSI14"] <= 68
            )
            if bullish_setup and pd.notna(row["ATR14"]):
                in_pos = True
                entry = float(row["Close"])
                sl = entry - (ATR_SL_MULTIPLIER * float(row["ATR14"]))
                target = entry + (ATR_TARGET_MULTIPLIER * float(row["ATR14"]))
        else:
            if float(row["Low"]) <= sl:
                ret = ((sl - entry) / entry) - SLIPPAGE_AND_FEES
                trades.append(ret)
                in_pos = False
            elif float(row["High"]) >= target:
                ret = ((target - entry) / entry) - SLIPPAGE_AND_FEES
                trades.append(ret)
                in_pos = False

    if not trades:
        return {"ticker": ticker, "trades": 0, "win_rate": 0.0, "cum_return_pct": 0.0}

    wins = sum(1 for r in trades if r > 0)
    equity = 1.0
    for r in trades:
        equity *= 1 + r
    return {
        "ticker": ticker,
        "trades": len(trades),
        "win_rate": round((wins / len(trades)) * 100, 1),
        "cum_return_pct": round((equity - 1) * 100, 2),
    }


if __name__ == "__main__":
    print(f"{'TICKER':<15} | {'TRADES':<6} | {'WIN RATE':<9} | {'NET RETURN (2Y)'}")
    print("-" * 52)
    for t in WATCHLIST:
        res = backtest_ticker(t)
        if res:
            print(f"{res['ticker']:<15} | {res['trades']:<6} | {res['win_rate']:>7.1f}% | {res['cum_return_pct']:>+8.2f}%")
