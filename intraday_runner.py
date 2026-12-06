import argparse
from datetime import datetime
import time
from zoneinfo import ZoneInfo
from intraday_engine import scan_market_intraday
from notifier import broadcast_intraday
from universe import get_nse_liquid_universe

IST = ZoneInfo("Asia/Kolkata")


def run_once(alerted_today: set[str]) -> None:
    tickers = get_nse_liquid_universe(limit=200)
    print(f"[{datetime.now(IST).strftime('%H:%M:%S IST')}] Scanning {len(tickers)} liquid NSE stocks...")
    nifty, picks = scan_market_intraday(tickers, top_n=5)

    fresh_picks = []
    for p in picks:
        key = f"{p['ticker']}:{p['signal']}"
        if key not in alerted_today:
            fresh_picks.append(p)
            alerted_today.add(key)

    if fresh_picks:
        broadcast_intraday(nifty, fresh_picks)
    else:
        print(f"NIFTY 50 Regime: {nifty['regime']} ({nifty.get('change_pct', 0):+}%). No new A+ setups right now.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true", help="Run continuously every 15 mins during market hours")
    args = parser.parse_args()

    seen: set[str] = set()
    if not args.loop:
        run_once(seen)
    else:
        print("Starting live NSE intraday scanner loop (09:30 - 14:45 IST)...")
        while True:
            now = datetime.now(IST)
            # Only scan Mon-Fri between 09:30 and 14:45 IST (avoids 9:15 noise and 3:15 auto-squareoff trap)
            in_window = now.weekday() < 5 and (
                (now.hour == 9 and now.minute >= 30) or (10 <= now.hour <= 13) or (now.hour == 14 and now.minute <= 45)
            )
            if in_window:
                run_once(seen)
                time.sleep(900)  # 15 minutes
            else:
                if now.hour >= 15:
                    print("Market window closed for today. Exiting cleanly.")
                    break
                time.sleep(60)
