import io
import pandas as pd
import requests

NIFTY200_CSV_URL = "https://archives.nseindia.com/content/indices/ind_nifty200list.csv"

# High-liquidity fallback universe if NSE blocks automated cloud IPs
FALLBACK_NSE_LIQUID = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "BHARTIARTL", "INFY", "SBIN", "ITC",
    "LT", "HINDUNILVR", "BAJFINANCE", "HCLTECH", "MARUTI", "SUNPHARMA", "M&M", "KOTAKBANK",
    "TITAN", "AXISBANK", "ULTRACEMCO", "NTPC", "ONGC", "TATAMOTORS", "ADANIENT", "ADANIPORTS",
    "POWERGRID", "COALINDIA", "BAJAJFINSV", "WIPRO", "JSWSTEEL", "TATASTEEL", "TRENT", "BEL",
    "HAL", "SIEMENS", "DLF", "VBL", "ZOMATO", "JIOFIN", "INDIGO", "GRASIM", "TECHM", "HINDALCO",
    "ASIANPAINT", "DRREDDY", "CIPLA", "APOLLOHOSP", "DIVISLAB", "EICHERMOT", "BPCL", "IOC",
    "GAIL", "PFC", "RECLTD", "IRFC", "RVNL", "BANKBARODA", "PNB", "CANBK", "CHOLAFIN", "SHRIRAMFIN",
    "TVSMOTOR", "HEROMOTOCO", "BAJAJ-AUTO", "BHEL", "ABB", "CUMMINSIND", "CGPOWER", "POLYCAB",
    "HAVELLS", "DIXON", "PERSISTENT", "COFORGE", "LTIM", "KPITTECH", "TATAPOWER", "JSWENERGY",
    "NHPC", "VEDL", "NMDC", "SAIL", "INDHOTEL", "LUPIN", "AUROPHARMA", "TORNTPHARM", "MAXHEALTH",
    "GODREJCP", "BRITANNIA", "DABUR", "MARICO", "COLPAL", "PIDILITIND", "SRF", "PIIND", "UPL",
    "INDUSINDBK", "FEDERALBNK", "IDFCFIRSTB", "AUBANK", "MUTHOOTFIN", "SBILIFE", "HDFCLIFE",
]


def get_nse_liquid_universe(limit: int = 200) -> list[str]:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/csv,text/plain,*/*",
    }
    try:
        resp = requests.get(NIFTY200_CSV_URL, headers=headers, timeout=10)
        if resp.status_code == 200 and "Symbol" in resp.text:
            df = pd.read_csv(io.StringIO(resp.text))
            symbols = [
                f"{str(s).strip()}.NS"
                for s in df["Symbol"].dropna().tolist()
                if str(s).strip() and "DUMMY" not in str(s).upper()
            ]
            if len(symbols) >= 50:
                return symbols[:limit]
    except Exception:
        pass
    return [f"{s}.NS" for s in FALLBACK_NSE_LIQUID[:limit]]
