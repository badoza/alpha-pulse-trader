import os
from dotenv import load_dotenv

load_dotenv()

# NSE Tickers use '.NS' suffix. Add/remove any NSE, BSE (.BO), or US tickers.
WATCHLIST = [
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "INFY.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "TATAMOTORS.NS",
    "ITC.NS",
    "LT.NS",
    "SUNPHARMA.NS",
    "BAJFINANCE.NS",
    "TRENT.NS",
]

# Strategy Thresholds
BUY_SCORE_THRESHOLD = 35       # Minimum combined score (-100 to +100) to trigger BUY
SELL_SCORE_THRESHOLD = -35     # Maximum combined score to trigger SELL
ATR_SL_MULTIPLIER = 1.5        # Stop-Loss distance = 1.5 x ATR(14)
ATR_TARGET_MULTIPLIER = 3.0    # Target distance = 3.0 x ATR(14) -> 1:2 Risk/Reward
EARNINGS_BLACKOUT_DAYS = 3     # Flag warning if earnings are within 3 days

# Position Sizing
CAPITAL_INR = float(os.getenv("CAPITAL_INR", "10000"))
MAX_RISK_PER_TRADE_PCT = float(os.getenv("MAX_RISK_PER_TRADE_PCT", "2.0"))

# AI Settings (Free tier defaults: gemini-3.8-flash or gemini-4-hydrogen)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()

# Notification Settings
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "").strip()
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "").strip()
ALERT_TO_EMAIL = os.getenv("ALERT_TO_EMAIL", SMTP_EMAIL).strip()

WHATSAPP_PHONE = os.getenv("WHATSAPP_PHONE", "").strip()
CALLMEBOT_API_KEY = os.getenv("CALLMEBOT_API_KEY", "").strip()
WHATSAPP_WEBHOOK_URL = os.getenv("WHATSAPP_WEBHOOK_URL", "").strip()
WHATSAPP_WEBHOOK_TOKEN = os.getenv("WHATSAPP_WEBHOOK_TOKEN", "").strip()

STATE_FILE = "alerts_history.json"
