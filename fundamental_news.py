from datetime import datetime, timezone
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET
import requests
import yfinance as yf
from config import EARNINGS_BLACKOUT_DAYS


def _fetch_google_news_rss(query: str, max_items: int = 5) -> list[str]:
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        headlines = []
        for item in root.findall(".//item")[:max_items]:
            title = item.findtext("title", "").strip()
            pub_date = item.findtext("pubDate", "").strip()
            if title:
                headlines.append(f"{title} ({pub_date[:16]})")
        return headlines
    except Exception:
        return []


def analyze_fundamentals_and_events(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    try:
        info = stock.info or {}
    except Exception:
        info = {}

    company_name = info.get("shortName") or info.get("longName") or ticker.replace(".NS", "")
    sector = info.get("sector", "Unknown")
    pe = info.get("trailingPE")
    forward_pe = info.get("forwardPE")
    roe = info.get("returnOnEquity")
    debt_to_equity = info.get("debtToEquity")
    rev_growth = info.get("revenueGrowth")
    profit_margin = info.get("profitMargins")

    # Fundamental Health Score (-20 to +20)
    fund_score = 0
    fund_notes = []

    if roe is not None:
        if roe >= 0.15:
            fund_score += 8
            fund_notes.append(f"Strong ROE ({roe*100:.1f}%)")
        elif roe < 0.05:
            fund_score -= 6
            fund_notes.append(f"Weak ROE ({roe*100:.1f}%)")

    if rev_growth is not None:
        if rev_growth >= 0.10:
            fund_score += 6
            fund_notes.append(f"Solid revenue growth ({rev_growth*100:.1f}%)")
        elif rev_growth < 0:
            fund_score -= 6
            fund_notes.append(f"Shrinking revenue ({rev_growth*100:.1f}%)")

    if debt_to_equity is not None:
        if debt_to_equity < 60:
            fund_score += 6
            fund_notes.append(f"Low debt (D/E {debt_to_equity:.1f})")
        elif debt_to_equity > 150:
            fund_score -= 8
            fund_notes.append(f"High leverage risk (D/E {debt_to_equity:.1f})")

    # Upcoming Corporate Calendar (Earnings / Dividends)
    upcoming_events = []
    earnings_warning = False
    try:
        cal = stock.calendar
        if isinstance(cal, dict):
            earnings_dates = cal.get("Earnings Date", [])
            if earnings_dates:
                next_e = earnings_dates[0]
                upcoming_events.append(f"Next Earnings: {next_e}")
                if hasattr(next_e, "year"):
                    days_away = (next_e - datetime.now(timezone.utc).date()).days
                    if 0 <= days_away <= EARNINGS_BLACKOUT_DAYS:
                        earnings_warning = True
            ex_div = cal.get("Ex-Dividend Date")
            if ex_div:
                upcoming_events.append(f"Ex-Dividend Date: {ex_div}")
    except Exception:
        pass

    # Recent News (Google News RSS + Yahoo Finance)
    headlines = _fetch_google_news_rss(f"{company_name} stock India", max_items=5)
    try:
        for item in (stock.news or [])[:3]:
            content = item.get("content", {})
            title = content.get("title") or item.get("title")
            if title and title not in headlines:
                headlines.append(title)
    except Exception:
        pass

    return {
        "company_name": company_name,
        "sector": sector,
        "pe_ratio": round(pe, 2) if isinstance(pe, (int, float)) else None,
        "forward_pe": round(forward_pe, 2) if isinstance(forward_pe, (int, float)) else None,
        "roe_pct": round(roe * 100, 2) if isinstance(roe, (int, float)) else None,
        "debt_to_equity": round(debt_to_equity, 2) if isinstance(debt_to_equity, (int, float)) else None,
        "revenue_growth_pct": round(rev_growth * 100, 2) if isinstance(rev_growth, (int, float)) else None,
        "profit_margin_pct": round(profit_margin * 100, 2) if isinstance(profit_margin, (int, float)) else None,
        "fund_score": fund_score,
        "fund_notes": fund_notes,
        "upcoming_events": upcoming_events,
        "earnings_warning": earnings_warning,
        "recent_news": headlines[:6],
    }
