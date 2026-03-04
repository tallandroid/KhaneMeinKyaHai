"""
Email Publisher — sends the daily meal plan via Gmail SMTP.

Uses Python stdlib only (smtplib + email) — no new dependency.

Setup:
  1. Enable 2-Factor Authentication on your Google account.
  2. Generate an App Password: Google Account → Security → App Passwords.
  3. Set EMAIL_SENDER, EMAIL_APP_PASSWORD, EMAIL_RECIPIENT in .env.

Why App Password and not your real password:
  Gmail blocks direct SMTP login with your account password.
  An App Password is a 16-character token that bypasses this.
"""

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587  # STARTTLS

MEAL_SLOT_ORDER = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]
SLOT_LABELS = {
    "breakfast": "🌅 Breakfast",
    "post_breakfast": "🍎 Mid-Morning Snack",
    "lunch": "🍛 Lunch",
    "evening_snack": "🫖 Evening Snack",
    "dinner": "🌙 Dinner",
}


def _build_html(date: str, meal_plan: dict, nutrition_report: dict, user_name: str) -> str:
    nr = nutrition_report or {}

    meal_rows = ""
    for slot in MEAL_SLOT_ORDER:
        meal = meal_plan.get(slot, {})
        if not meal:
            continue
        label = SLOT_LABELS.get(slot, slot)
        ingredients = ", ".join(meal.get("ingredients", [])[:6])
        if len(meal.get("ingredients", [])) > 6:
            ingredients += "…"

        courses = meal.get("courses", [])
        if len(courses) > 1:
            courses_html = ""
            for i, course in enumerate(courses, 1):
                c_name = course.get("recipe_name", "?")
                c_cuisine = course.get("cuisine_type", "").replace("_", " ").title()
                c_desc = course.get("description", "")[:80]
                c_kcal = course.get("estimated_calories", "?")
                c_protein = course.get("protein_g", "?")
                courses_html += (
                    f"<div style='margin-bottom:6px;'>"
                    f"<strong style='font-size:14px;'>Course {i}: {c_name}</strong>"
                    f"<span style='color:#888;font-size:11px;margin-left:6px;'>{c_cuisine}</span><br>"
                    f"<span style='color:#666;font-size:12px;'>{c_desc}</span><br>"
                    f"<span style='font-size:11px;color:#999;'>🔥 {c_kcal} kcal &nbsp;|&nbsp; P:{c_protein}g</span>"
                    f"</div>"
                )
            slot_summary = (
                f"<div style='margin-top:6px;padding-top:6px;border-top:1px dashed #f0e6d3;font-size:12px;color:#777;'>"
                f"Slot total: 🔥 {meal.get('estimated_calories','?')} kcal &nbsp;|&nbsp;"
                f"💪 P:{meal.get('protein_g','?')}g &nbsp;"
                f"🌾 C:{meal.get('carbs_g','?')}g &nbsp;"
                f"🧈 F:{meal.get('fat_g','?')}g &nbsp;|&nbsp;"
                f"⏱ Prep {meal.get('prep_time','?')}min + Cook {meal.get('cook_time','?')}min"
                f"</div>"
            )
            body_html = courses_html + slot_summary
        else:
            body_html = (
                f"<strong style='font-size:15px;'>{meal.get('recipe_name','')}</strong>"
                f"<span style='color:#888;font-size:12px;margin-left:8px;'>{meal.get('cuisine_type','').replace('_',' ').title()}</span><br>"
                f"<span style='color:#555;font-size:13px;'>{meal.get('description','')[:100]}</span><br>"
                f"<span style='font-size:12px;color:#777;margin-top:4px;display:inline-block;'>"
                f"🔥 {meal.get('estimated_calories','?')} kcal &nbsp;|&nbsp;"
                f"💪 P:{meal.get('protein_g','?')}g &nbsp;"
                f"🌾 C:{meal.get('carbs_g','?')}g &nbsp;"
                f"🧈 F:{meal.get('fat_g','?')}g &nbsp;|&nbsp;"
                f"⏱ Prep {meal.get('prep_time','?')}min + Cook {meal.get('cook_time','?')}min"
                f"</span>"
            )

        meal_rows += f"""
        <tr>
          <td style="padding:14px 16px;border-bottom:1px solid #f0e6d3;vertical-align:top;width:140px;">
            <strong style="color:#c0541a;">{label}</strong>
          </td>
          <td style="padding:14px 16px;border-bottom:1px solid #f0e6d3;">
            {body_html}<br>
            <span style="font-size:12px;color:#aaa;">🛒 {ingredients}</span>
          </td>
        </tr>"""

    dietician_note = ""
    if nr.get("dietician_notes"):
        dietician_note = f"""
        <tr>
          <td colspan="2" style="padding:12px 16px;background:#f0f7f0;border-radius:4px;font-size:13px;color:#4a7c59;">
            🩺 <strong>Dietician:</strong> {nr['dietician_notes'][:200]}
          </td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#fdf6ee;font-family:'Segoe UI',Arial,sans-serif;">
  <div style="max-width:640px;margin:32px auto;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(0,0,0,0.08);">

    <!-- Header -->
    <div style="background:linear-gradient(135deg,#c0541a,#e8823a);padding:28px 24px;text-align:center;">
      <h1 style="margin:0;color:#fff;font-size:22px;letter-spacing:0.5px;">🍽️ KhaneMeinKyaHai</h1>
      <p style="margin:6px 0 0;color:#ffe8d6;font-size:14px;">Daily Meal Plan for {user_name} — {date}</p>
    </div>

    <!-- Meal Table -->
    <table style="width:100%;border-collapse:collapse;">
      {meal_rows}
      {dietician_note}
    </table>

    <!-- Nutrition Summary -->
    <div style="background:#fdf6ee;padding:20px 24px;margin:0;">
      <h3 style="margin:0 0 12px;color:#c0541a;font-size:14px;text-transform:uppercase;letter-spacing:1px;">📊 Daily Totals</h3>
      <table style="width:100%;border-collapse:collapse;">
        <tr>
          <td style="padding:6px 0;font-size:13px;">🔥 Calories</td>
          <td style="padding:6px 0;font-size:13px;text-align:right;">
            <strong>{nr.get('total_calories','?')}</strong> / {nr.get('target_calories',2200)} kcal
          </td>
        </tr>
        <tr>
          <td style="padding:6px 0;font-size:13px;">💪 Protein</td>
          <td style="padding:6px 0;font-size:13px;text-align:right;">
            <strong>{nr.get('total_protein_g','?')}g</strong> / {nr.get('target_protein_g',120)}g
          </td>
        </tr>
        <tr>
          <td style="padding:6px 0;font-size:13px;">🌾 Carbs</td>
          <td style="padding:6px 0;font-size:13px;text-align:right;">
            <strong>{nr.get('total_carbs_g','?')}g</strong> / {nr.get('target_carbs_g',250)}g
          </td>
        </tr>
        <tr>
          <td style="padding:6px 0;font-size:13px;">🧈 Fat</td>
          <td style="padding:6px 0;font-size:13px;text-align:right;">
            <strong>{nr.get('total_fat_g','?')}g</strong> / {nr.get('target_fat_g',70)}g
          </td>
        </tr>
      </table>
    </div>

    <!-- Footer -->
    <div style="padding:16px 24px;text-align:center;border-top:1px solid #f0e6d3;">
      <p style="margin:0;font-size:12px;color:#bbb;">Bon appétit! Stay healthy, stay strong. 🙏</p>
    </div>

  </div>
</body>
</html>"""


def _build_plain(plain_message: str) -> str:
    """Strip emoji-heavy markdown for plain-text fallback."""
    return plain_message.replace("*", "").replace("_", "")


def send_email(plain_message: str, date: str, meal_plan: dict, nutrition_report: dict, user_profile: dict) -> dict:
    """
    Send the daily meal plan via Gmail SMTP.
    Falls back gracefully when credentials are not configured.
    """
    sender = os.getenv("EMAIL_SENDER")
    app_password = os.getenv("EMAIL_APP_PASSWORD")
    recipient = os.getenv("EMAIL_RECIPIENT") or sender  # default: send to self

    if not sender or not app_password:
        logger.info("Email: EMAIL_SENDER / EMAIL_APP_PASSWORD not configured — skipping (stubbed).")
        return {"status": "stubbed", "channel": "email", "reason": "no credentials"}

    user_name = user_profile.get("name", "User")
    subject = f"🍽️ Your Meal Plan for {date} — KhaneMeinKyaHai"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"KhaneMeinKyaHai <{sender}>"
    msg["To"] = recipient

    msg.attach(MIMEText(_build_plain(plain_message), "plain", "utf-8"))
    msg.attach(MIMEText(_build_html(date, meal_plan, nutrition_report, user_name), "html", "utf-8"))

    try:
        with smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(sender, app_password)
            server.sendmail(sender, recipient, msg.as_string())

        logger.info(f"Email: sent to {recipient}")
        return {"status": "sent", "channel": "email", "recipient": recipient}

    except smtplib.SMTPAuthenticationError:
        logger.error("Email: authentication failed — check EMAIL_APP_PASSWORD (use a Gmail App Password, not your account password).")
        return {"status": "error", "channel": "email", "error": "auth_failed"}
    except Exception as exc:
        logger.error(f"Email: failed — {exc}")
        return {"status": "error", "channel": "email", "error": str(exc)}
