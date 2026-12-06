import json
import re
from google import genai
from config import GEMINI_API_KEY, GEMINI_MODEL


def run_ai_analyst(tech: dict, fund: dict, combined_score: int) -> dict:
    fallback = {
        "verdict": "BUY" if combined_score > 0 else "SELL",
        "confidence": "MEDIUM",
        "catalyst_summary": "Quantitative signal triggered (AI key not configured or skipped).",
        "key_risk": "Verify upcoming quarterly results and broad NIFTY 50 trend before entry.",
    }

    if not GEMINI_API_KEY:
        return fallback

    prompt = f"""
You are a senior institutional equity analyst and risk manager specializing in Indian equities.
Analyze the quantitative data, fundamentals, upcoming corporate events, and live news below.

COMPANY: {fund['company_name']} ({tech['ticker']}) | Sector: {fund['sector']}
PRICE: {tech['price']} ({tech['change_pct']}% today) | Weekly Trend: {tech['weekly_trend']}
TECHNICAL SCORE: {tech['tech_score']}/100 | FUNDAMENTAL SCORE: {fund['fund_score']}/20 | COMBINED: {combined_score}
TECHNICAL SIGNALS: {', '.join(tech['tech_reasons'])}
KEY METRICS: RSI={tech['rsi14']}, RelVol={tech['rel_vol']}x, P/E={fund['pe_ratio']}, ROE={fund['roe_pct']}%, RevGrowth={fund['revenue_growth_pct']}%, D/E={fund['debt_to_equity']}
UPCOMING EVENTS: {', '.join(fund['upcoming_events']) if fund['upcoming_events'] else 'None listed'}
EARNINGS WITHIN 3 DAYS WARNING: {fund['earnings_warning']}
RECENT NEWS HEADLINES:
{chr(10).join('- ' + h for h in fund['recent_news']) if fund['recent_news'] else '- No major recent headlines found.'}

Return ONLY valid JSON with these exact keys:
{{
  "verdict": "STRONG BUY" | "BUY" | "HOLD" | "SELL" | "STRONG SELL",
  "confidence": "HIGH" | "MEDIUM" | "LOW",
  "catalyst_summary": "2 concise sentences explaining why price is likely moving and how news/events support or contradict the chart.",
  "key_risk": "1 concise sentence naming the biggest downside risk or invalidation trigger."
}}
"""
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
        )
        raw = (response.text or "").strip()
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            parsed = json.loads(match.group(0))
            return {
                "verdict": parsed.get("verdict", fallback["verdict"]),
                "confidence": parsed.get("confidence", "MEDIUM"),
                "catalyst_summary": parsed.get("catalyst_summary", fallback["catalyst_summary"]),
                "key_risk": parsed.get("key_risk", fallback["key_risk"]),
            }
    except Exception as exc:
        fallback["catalyst_summary"] = f"Quant signal valid; AI synthesis unavailable ({type(exc).__name__})."
    return fallback
