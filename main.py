import argparse
from datetime import date
import json
import os
from ai_analyst import run_ai_analyst
from config import BUY_SCORE_THRESHOLD, SELL_SCORE_THRESHOLD, STATE_FILE, WATCHLIST
from fundamental_news import analyze_fundamentals_and_events
from notifier import format_whatsapp_text, send_email, send_whatsapp
from technical_engine import analyze_technicals


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}
    return {}


def save_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)


def run_scan(mode: str, force_send: bool = False) -> None:
    state = load_state()
    today_str = str(date.today())
    actionable = []

    print(f"=== Running Alpha Pulse Scan | Mode: {mode.upper()} | Date: {today_str} ===")

    for ticker in WATCHLIST:
        tech = analyze_technicals(ticker)
        if not tech:
            print(f"[-] {ticker}: insufficient data, skipped.")
            continue

        fund = analyze_fundamentals_and_events(ticker)
        combined_score = max(-100, min(100, tech["tech_score"] + fund["fund_score"]))

        raw_signal = "HOLD"
        if combined_score >= BUY_SCORE_THRESHOLD:
            raw_signal = "BUY"
        elif combined_score <= SELL_SCORE_THRESHOLD:
            raw_signal = "SELL"

        print(
            f"[*] {ticker:<14} | Price: {tech['price']:<9} | "
            f"Tech: {tech['tech_score']:+4d} | Fund: {fund['fund_score']:+3d} | "
            f"Total: {combined_score:+4d} | {raw_signal}"
        )

        # In weekly mode, include top movers even if borderline; in daily mode, only strong signals
        should_analyze = raw_signal in ("BUY", "SELL") or (mode == "weekly" and abs(combined_score) >= 25)
        if not should_analyze:
            continue

        # Deduplicate: skip if we already sent the exact same direction for this ticker today
        dedup_key = f"{ticker}:{raw_signal}"
        if not force_send and mode == "daily" and state.get(dedup_key) == today_str:
            print(f"    -> Already alerted {dedup_key} today, skipping duplicate.")
            continue

        ai_result = run_ai_analyst(tech, fund, combined_score)
        if ai_result["verdict"] == "HOLD" and mode == "daily":
            print(f"    -> AI downgraded {ticker} to HOLD based on news/risk.")
            continue

        actionable.append(
            {
                "tech": tech,
                "fund": fund,
                "combined_score": combined_score,
                "ai": ai_result,
            }
        )
        state[dedup_key] = today_str

    if actionable:
        actionable.sort(key=lambda x: abs(x["combined_score"]), reverse=True)
        msg = format_whatsapp_text(actionable, mode)
        print("\n" + msg)
        send_email(actionable, mode)
        send_whatsapp(msg)
        save_state(state)
    else:
        print("\nNo high-conviction Buy/Sell signals triggered on this scan. Capital stays protected in cash.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["daily", "weekly"], default="daily")
    parser.add_argument("--force", action="store_true", help="Ignore daily deduplication cache")
    args = parser.parse_args()
    run_scan(mode=args.mode, force_send=args.force)
