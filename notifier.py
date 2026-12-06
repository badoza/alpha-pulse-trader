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


def _currency(ticker: str) -> str:
    return "₹" if ticker.endswith((".NS", ".BO")) else "$"


def format_whatsapp_text(signals: list[dict], mode: str) -> str:
    lines = [f"*ALPHA PULSE ({mode.upper()} SCAN)*", ""]
    for s in signals:
        t, f, ai = s["tech"], s["fund"], s["ai"]
        cur = _currency(t["ticker"])
        verdict = ai["verdict"]
        emoji = "🟢" if "BUY" in verdict else ("🔴" if "SELL" in verdict else "🟡")

        lines.append(f"{emoji} *{verdict}* | {f['company_name']} ({t['ticker']})")
        lines.append(f"Price: {cur}{t['price']} ({t['change_pct']:+}%) | Score: {s['combined_score']}")
        lines.append(f"Weekly: {t['weekly_trend']} | RSI: {t['rsi14']} | Vol: {t['rel_vol']}x")

        if "BUY" in verdict:
            bp = t["buy_plan"]
            lines.append(
                f"Plan: Entry {cur}{bp['entry']} | SL {cur}{bp['stop_loss']} | Target {cur}{bp['target']} | Qty: {bp['suggested_qty']}"
            )
        elif "SELL" in verdict:
            sp = t["sell_plan"]
            lines.append(
                f"Plan: Exit/Short {cur}{sp['exit_or_short']} | SL {cur}{sp['stop_loss']} | Target {cur}{sp['target']}"
            )

        if f["earnings_warning"]:
            lines.append("⚠️ *EARNINGS ALERT:* Results within 3 days - size carefully!")
        lines.append(f"AI Thesis: {ai['catalyst_summary']}")
        lines.append(f"Risk: {ai['key_risk']}")
        lines.append("-" * 28)

    return "\n".join(lines)


def send_whatsapp(message: str) -> None:
    # Option A: Custom Webhook (Self-hosted WhatsApp gateway / Meta Cloud API proxy)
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

    # Option B: Free CallMeBot Personal WhatsApp API
    if WHATSAPP_PHONE and CALLMEBOT_API_KEY:
        # CallMeBot works best under ~1800 chars per message; chunk if needed
        chunks = [message[i : i + 1500] for i in range(0, len(message), 1500)]
        for chunk in chunks:
            url = (
                f"https://api.callmebot.com/whatsapp.php"
                f"?phone={WHATSAPP_PHONE}&text={quote_plus(chunk)}&apikey={CALLMEBOT_API_KEY}"
            )
            try:
                r = requests.get(url, timeout=15)
                print(f"[WhatsApp CallMeBot] HTTP {r.status_code}")
            except Exception as exc:
                print(f"[WhatsApp CallMeBot Error] {exc}")


def send_email(signals: list[dict], mode: str) -> None:
    if not (SMTP_EMAIL and SMTP_APP_PASSWORD and ALERT_TO_EMAIL):
        print("[Email] Skipped (SMTP credentials not configured).")
        return

    cards = []
    for s in signals:
        t, f, ai = s["tech"], s["fund"], s["ai"]
        cur = _currency(t["ticker"])
        verdict = ai["verdict"]
        color = "#137333" if "BUY" in verdict else ("#c5221f" if "SELL" in verdict else "#b06000")

        plan_html = ""
        if "BUY" in verdict:
            bp = t["buy_plan"]
            plan_html = (
                f"<b>Entry:</b> {cur}{bp['entry']} &nbsp;|&nbsp; "
                f"<b>Stop-Loss:</b> {cur}{bp['stop_loss']} &nbsp;|&nbsp; "
                f"<b>Target (1:2 RR):</b> {cur}{bp['target']} &nbsp;|&nbsp; "
                f"<b>Max Safe Qty:</b> {bp['suggested_qty']}"
            )
        elif "SELL" in verdict:
            sp = t["sell_plan"]
            plan_html = (
                f"<b>Exit/Short:</b> {cur}{sp['exit_or_short']} &nbsp;|&nbsp; "
                f"<b>Stop-Loss:</b> {cur}{sp['stop_loss']} &nbsp;|&nbsp; "
                f"<b>Target:</b> {cur}{sp['target']}"
            )

        events_str = ", ".join(f["upcoming_events"]) if f["upcoming_events"] else "None scheduled"
        cards.append(
            f"""
            <div style="border-left:5px solid {color}; padding:12px 16px; margin-bottom:16px; background:#f8f9fa; border-radius:6px;">
              <h3 style="margin:0 0 6px 0; color:{color};">{verdict} ({ai['confidence']}) — {f['company_name']} [{t['ticker']}]</h3>
              <p style="margin:4px 0;"><b>Price:</b> {cur}{t['price']} ({t['change_pct']:+}%) | <b>Score:</b> {s['combined_score']} | <b>Weekly Trend:</b> {t['weekly_trend']} | <b>RSI:</b> {t['rsi14']}</p>
              <p style="margin:4px 0;">{plan_html}</p>
              <p style="margin:4px 0;"><b>Fundamentals:</b> P/E {f['pe_ratio']} | ROE {f['roe_pct']}% | Rev Growth {f['revenue_growth_pct']}% | D/E {f['debt_to_equity']}</p>
              <p style="margin:4px 0;"><b>Upcoming Events:</b> {events_str}</p>
              <p style="margin:6px 0 2px 0;"><b>AI Research Note:</b> {ai['catalyst_summary']}</p>
              <p style="margin:2px 0; color:#5f6368;"><b>Key Risk:</b> {ai['key_risk']}</p>
            </div>
            """
        )

    html_body = f"""
    <html><body style="font-family: Arial, sans-serif; color:#202124;">
      <h2>Alpha Pulse Market Scan ({mode.upper()})</h2>
      {''.join(cards)}
      <p style="font-size:12px; color:#5f6368;">Automated personal decision-support alert. Verify liquidity, broker margins, and risk limits before executing trades.</p>
    </body></html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Alpha Pulse] {len(signals)} Actionable Signal(s) — {mode.upper()}"
    msg["From"] = SMTP_EMAIL
    msg["To"] = ALERT_TO_EMAIL
    msg.attach(MIMEText(format_whatsapp_text(signals, mode), "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
            server.sendmail(SMTP_EMAIL, [ALERT_TO_EMAIL], msg.as_string())
        print("[Email] Alert sent successfully.")
    except Exception as exc:
        print(f"[Email Error] {exc}")
