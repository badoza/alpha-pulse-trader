import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import quote_plus
import requests
from config import (
    ALERT_TO_EMAIL,
    CALLMEBOT_API_KEY,
    SMTP_APP_PASSWORD,
    SMTP_EMAIL,
    WHATSAPP_PHONE,
    WHATSAPP_WEBHOOK_TOKEN,
    WHATSAPP_WEBHOOK_URL,
)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()


def format_intraday_alert(nifty: dict, picks: list[dict]) -> str:
    lines = [
        f"⚡ *ALPHA PULSE INTRADAY SCAN*",
        f"NIFTY 50: {nifty.get('nifty_price', 'N/A')} ({nifty.get('change_pct', 0):+}%) | Regime: *{nifty['regime']}*",
        "",
    ]
    for p in picks:
        icon = "🟢" if "BUY" in p["signal"] else "🔴"
        lines.extend(
            [
                f"{icon} *{p['signal']} — {p['ticker']}* (Kite NSE)",
                f"Price: ₹{p['price']} ({p['day_chg_pct']:+}%) | VWAP: ₹{p['vwap']} | RSI: {p['rsi']} | Vol: {p['rel_vol']}x",
                f"🎯 Entry: ₹{p['entry']} | 🛑 Strict SL: ₹{p['stop_loss']}",
                f"💰 T1 (1.5R): ₹{p['target_1']} | T2 (2.5R): ₹{p['target_2']}",
                f"🛡️ Safe Qty: {p['safe_qty']} shares (Max Risk: ₹{p['max_risk_inr']})",
                f"Why: {', '.join(p['reasons'])}",
                f"Candle: {p['candle_time']}",
                "-" * 26,
            ]
        )
    lines.append("⚠️ Place SL order on Kite immediately after entry. Square off before 3:15 PM IST.")
    return "\n".join(lines)


def send_telegram(message: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("[Telegram] Skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set).")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"},
            timeout=15,
        )
        print(f"[Telegram] HTTP {r.status_code}")
    except Exception as exc:
        print(f"[Telegram Error] {exc}")


def send_whatsapp(message: str) -> None:
    if WHATSAPP_WEBHOOK_URL:
        headers = {"Content-Type": "application/json"}
        if WHATSAPP_WEBHOOK_TOKEN:
            headers["Authorization"] = f"Bearer {WHATSAPP_WEBHOOK_TOKEN}"
        try:
            r = requests.post(
                WHATSAPP_WEBHOOK_URL,
                json={"phone": WHATSAPP_PHONE, "message": message},
                headers=headers,
                timeout=15,
            )
            print(f"[WhatsApp Webhook] HTTP {r.status_code}")
            return
        except Exception as exc:
            print(f"[WhatsApp Webhook Error] {exc}")

    if WHATSAPP_PHONE and CALLMEBOT_API_KEY:
        url = (
            f"https://api.callmebot.com/whatsapp.php"
            f"?phone={WHATSAPP_PHONE}&text={quote_plus(message[:1500])}&apikey={CALLMEBOT_API_KEY}"
        )
        try:
            r = requests.get(url, timeout=15)
            print(f"[WhatsApp CallMeBot] HTTP {r.status_code}")
        except Exception as exc:
            print(f"[WhatsApp CallMeBot Error] {exc}")


def send_plain_email(subject: str, body: str) -> None:
    if not (SMTP_EMAIL and SMTP_APP_PASSWORD and ALERT_TO_EMAIL):
        print("[Email] Skipped (SMTP credentials not set).")
        return
    msg = MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = SMTP_EMAIL
    msg["To"] = ALERT_TO_EMAIL
    msg.attach(MIMEText(body, "plain"))
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
            server.sendmail(SMTP_EMAIL, [ALERT_TO_EMAIL], msg.as_string())
        print("[Email] Sent successfully.")
    except Exception as exc:
        print(f"[Email Error] {exc}")


def broadcast_intraday(nifty: dict, picks: list[dict]) -> None:
    text = format_intraday_alert(nifty, picks)
    print("\n" + text)
    send_telegram(text)
    send_whatsapp(text)
    send_plain_email(f"[Alpha Pulse] {len(picks)} Intraday Setup(s) | NIFTY {nifty['regime']}", text)
