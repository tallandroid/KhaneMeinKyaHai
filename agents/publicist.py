"""
The Publicist — formats the validated daily meal plan into a rich message
and dispatches it to the configured publishing channels.

Currently supports:
  - Console (always on — development/fallback)
  - Telegram (stubbed — real publisher ready, needs bot token)
  - WhatsApp (stubbed interface)
  - Gmail via SMTP (needs EMAIL_SENDER + EMAIL_APP_PASSWORD)
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)

MEAL_EMOJIS = {
    "breakfast": "🌅",
    "post_breakfast": "🍎",
    "lunch": "🍛",
    "evening_snack": "🫖",
    "dinner": "🌙",
}

SLOT_LABELS = {
    "breakfast": "Breakfast",
    "post_breakfast": "Mid-Morning Snack",
    "lunch": "Lunch",
    "evening_snack": "Evening Snack",
    "dinner": "Dinner",
}


def _format_meal_message(date: str, meal_plan: dict, nutrition_report: dict, user_name: str = "Harsh") -> str:
    """Compose the rich daily meal plan message."""
    lines = [
        f"🍽️  *KhaneMeinKyaHai — Daily Meal Plan*",
        f"📅  *{date}*  |  For {user_name}",
        "─" * 38,
    ]

    slots = ["breakfast", "post_breakfast", "lunch", "evening_snack", "dinner"]
    for slot in slots:
        meal = meal_plan.get(slot, {})
        if not meal:
            continue
        emoji = MEAL_EMOJIS.get(slot, "🥘")
        label = SLOT_LABELS.get(slot, slot)
        kcal = meal.get("estimated_calories", "?")
        protein = meal.get("protein_g", "?")
        carbs = meal.get("carbs_g", "?")
        fat = meal.get("fat_g", "?")
        prep = meal.get("prep_time", "?")
        cook = meal.get("cook_time", "?")

        courses = meal.get("courses", [])
        lines.append(f"\n{emoji}  *{label}*")

        if len(courses) > 1:
            # Multi-course slot: list each course individually
            for i, course in enumerate(courses, 1):
                c_name = course.get("recipe_name", "?")
                c_cuisine = course.get("cuisine_type", "").replace("_", " ").title()
                c_desc = course.get("description", "")
                c_kcal = course.get("estimated_calories", "?")
                c_protein = course.get("protein_g", "?")
                lines.append(f"   🍴  Course {i}: *{c_name}*  [{c_cuisine}]")
                lines.append(f"       📝  {c_desc[:70]}{'...' if len(c_desc) > 70 else ''}")
                lines.append(f"       🔥  {c_kcal} kcal  |  P:{c_protein}g")
            lines.append(f"   ─────────────────────────────")
            lines.append(f"   📊  Slot total: {kcal} kcal  |  P:{protein}g  C:{carbs}g  F:{fat}g")
        else:
            # Single-course slot: classic display
            name = meal.get("recipe_name", "TBD")
            cuisine = meal.get("cuisine_type", "").replace("_", " ").title()
            description = meal.get("description", "")
            lines.append(f"   🍴  {name}  [{cuisine}]")
            lines.append(f"   📝  {description[:80]}{'...' if len(description) > 80 else ''}")
            lines.append(f"   🔥  {kcal} kcal  |  P:{protein}g  C:{carbs}g  F:{fat}g")

        lines.append(f"   ⏱️  Prep {prep}min + Cook {cook}min")
        ingredients = meal.get("ingredients", [])
        if ingredients:
            top_ingredients = ingredients[:5]
            lines.append(f"   🛒  {', '.join(top_ingredients)}{'...' if len(ingredients) > 5 else ''}")

    # Nutrition summary
    lines.append("\n" + "─" * 38)
    lines.append("📊  *Daily Nutrition Summary*")
    nr = nutrition_report or {}
    lines.append(
        f"   🔥 Calories: {nr.get('total_calories', '?')} / {nr.get('target_calories', 2200)} kcal"
    )
    lines.append(
        f"   💪 Protein:  {nr.get('total_protein_g', '?')}g / {nr.get('target_protein_g', 120)}g"
    )
    lines.append(
        f"   🌾 Carbs:    {nr.get('total_carbs_g', '?')}g / {nr.get('target_carbs_g', 250)}g"
    )
    lines.append(
        f"   🧈 Fat:      {nr.get('total_fat_g', '?')}g / {nr.get('target_fat_g', 70)}g"
    )

    notes = nr.get("dietician_notes", "")
    if notes:
        lines.append(f"\n🩺  *Dietician:* {notes[:120]}")

    lines.append("\n" + "─" * 38)
    lines.append("_Bon appétit! Stay healthy, stay strong._ 🙏")

    return "\n".join(lines)


def run_publicist(state: dict) -> dict:
    """
    Publicist node for LangGraph.
    Reads: meal_plan, nutrition_report, user_profile, date
    Writes: published_message
    """
    meal_plan = state["meal_plan"]
    nutrition_report = state.get("nutrition_report", {})
    user_profile = state["user_profile"]
    date = state["date"]
    user_name = user_profile.get("name", "User")

    message = _format_meal_message(date, meal_plan, nutrition_report, user_name)

    # ── Console output (always) ──────────────────────────────────────
    print("\n" + "=" * 50)
    print(message)
    print("=" * 50 + "\n")

    # ── Telegram (with inline feedback buttons) ───────────────────────
    from publishers.telegram_publisher import send_telegram_message
    telegram_result = send_telegram_message(message, user_profile, date=date)
    logger.info(f"Telegram dispatch: {telegram_result}")

    # ── WhatsApp ─────────────────────────────────────────────────────
    from publishers.whatsapp_publisher import send_whatsapp_message
    whatsapp_result = send_whatsapp_message(message, user_profile)
    logger.info(f"WhatsApp dispatch: {whatsapp_result}")

    # ── Email (Gmail SMTP) ────────────────────────────────────────────
    from publishers.email_publisher import send_email
    email_result = send_email(message, date, meal_plan, nutrition_report, user_profile)
    logger.info(f"Email dispatch: {email_result}")

    return {**state, "published_message": message}
