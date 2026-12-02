"""
Email alert service.
Uses Resend (preferred) or Brevo free-tier API to send deal digest emails.
If RESEND_API_KEY is absent, falls back to in-app toast payload only — no crash.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def _resend_key() -> str:
    return os.environ.get("RESEND_API_KEY", "")


def _brevo_key() -> str:
    return os.environ.get("BREVO_API_KEY", "")


def _has_email_provider() -> bool:
    k = _resend_key()
    return bool(k) and k != "your_key_here"


def _build_email_html(matches: list[dict], household_suburb: str) -> str:
    rows = "".join(
        f"<tr><td style='padding:6px 12px'>{m['name']}</td>"
        f"<td style='padding:6px 12px;color:#16a34a;font-weight:bold'>{m['discount_pct']}% off</td>"
        f"<td style='padding:6px 12px'>{m['store_name']}</td>"
        f"<td style='padding:6px 12px;font-weight:bold'>${m['pack_price']:.2f}</td></tr>"
        for m in matches
    )
    return f"""
    <html><body style="font-family:system-ui,sans-serif;max-width:600px;margin:auto">
    <h2 style="color:#16a34a">🛒 KiwiCart AI — Your Daily Deal Digest</h2>
    <p>Hi neighbour in <strong>{household_suburb or 'Wellington'}</strong>! 
       Your favourite items are on special today:</p>
    <table style="width:100%;border-collapse:collapse;border:1px solid #e5e7eb">
      <thead><tr style="background:#f9fafb">
        <th style="padding:8px 12px;text-align:left">Item</th>
        <th style="padding:8px 12px;text-align:left">Discount</th>
        <th style="padding:8px 12px;text-align:left">Store</th>
        <th style="padding:8px 12px;text-align:left">Price</th>
      </tr></thead>
      <tbody>{rows}</tbody>
    </table>
    <p style="margin-top:20px;color:#6b7280;font-size:12px">
      Sent by KiwiCart AI · 
      <a href="http://localhost:3000/radar">View all deals</a>
    </p>
    </body></html>
    """


async def send_deal_alert(
    to_email: str,
    matches: list[dict],
    household_suburb: str = "",
) -> dict:
    """
    Send a deal digest email.
    Returns {"sent": True/False, "provider": "resend"|"brevo"|"none", "preview": html}
    """
    html = _build_email_html(matches, household_suburb)
    today = date.today().strftime("%d %b %Y")

    if not _has_email_provider():
        return {
            "sent": False,
            "provider": "none",
            "reason": "RESEND_API_KEY not configured — showing in-app toast instead",
            "preview": html,
            "matches": matches,
        }

    # Try Resend
    resend_key = _resend_key()
    if resend_key and resend_key != "your_key_here":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {resend_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": "KiwiCart AI <deals@kiwicart.app>",
                        "to": [to_email],
                        "subject": f"🛒 Your KiwiCart Deal Digest — {today}",
                        "html": html,
                    },
                )
                resp.raise_for_status()
                return {"sent": True, "provider": "resend", "data": resp.json()}
        except Exception as e:
            print(f"[email] Resend failed: {e}")

    # Try Brevo fallback
    brevo_key = _brevo_key()
    if brevo_key and brevo_key != "your_key_here":
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={
                        "api-key": brevo_key,
                        "Content-Type": "application/json",
                    },
                    json={
                        "sender": {"name": "KiwiCart AI", "email": "deals@kiwicart.app"},
                        "to": [{"email": to_email}],
                        "subject": f"🛒 Your KiwiCart Deal Digest — {today}",
                        "htmlContent": html,
                    },
                )
                resp.raise_for_status()
                return {"sent": True, "provider": "brevo", "data": resp.json()}
        except Exception as e:
            print(f"[email] Brevo failed: {e}")

    return {
        "sent": False,
        "provider": "none",
        "reason": "All email providers failed",
        "preview": html,
    }
