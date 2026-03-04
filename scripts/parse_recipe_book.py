"""
scripts/parse_recipe_book.py

Parses "Team 9to5fit - Recipe Book 4.3.pdf" and outputs structured JSON
compatible with data/stub_recipes.py schema.

Output: data/recipe_book_recipes.json

Usage:
    python scripts/parse_recipe_book.py
    python scripts/parse_recipe_book.py --pdf path/to/other.pdf --out data/out.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

# ── ensure project root on path ──────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))

PDF_DEFAULT = Path(__file__).parent.parent / "data" / "archive" / "Team 9to5fit - Recipe Book 4.3.pdf"
OUT_DEFAULT = Path(__file__).parent.parent / "data" / "recipe_book_recipes.json"

# ── Section → meal_type mapping ──────────────────────────────────────────────
SECTION_MAP = {
    "BEVERAGES": ("beverage", "vegetarian"),
    "BREAKFAST":  ("breakfast", None),          # dietary inferred per recipe
    "LUNCH":      ("lunch", "vegetarian"),
    "LUNCH/DINNER": ("lunch", "vegetarian"),
    "NON-VEG":    ("lunch", "non_vegetarian"),
    "NON VEG":    ("lunch", "non_vegetarian"),
    "NON-VEG.":   ("lunch", "non_vegetarian"),
    "SNACKS":     ("evening_snack", None),
    "SNACKS/SIDES": ("evening_snack", None),
    "SIDES":      ("evening_snack", None),
    "DESSERTS":   ("dessert", "vegetarian"),
    "DESSERT":    ("dessert", "vegetarian"),
}

# Keywords that flag a recipe as non-vegetarian
NON_VEG_KEYWORDS = {
    "chicken", "mutton", "lamb", "fish", "prawn", "shrimp", "egg", "eggs",
    "tuna", "salmon", "basa", "surmai", "rohu", "tilapia", "meat", "beef",
    "pork", "turkey", "bacon", "keema", "drumstick", "lollipop", "burger",
    "seafood", "anchovy",
}

# Section-only page patterns
SECTION_ONLY = {
    "BEVERAGES", "BREAKFAST", "LUNCH/DINNER", "LUNCH", "DINNER",
    "NON-VEG.", "NON-VEG", "NON VEG", "SNACKS/SIDES", "SNACKS",
    "DESSERTS", "DESSERT", "SIDES",
}


# ── helpers ──────────────────────────────────────────────────────────────────

def _parse_float(s: str) -> float | None:
    s = s.strip().lower().replace("g", "").replace("cal", "").replace("kcal", "")
    try:
        return float(s)
    except ValueError:
        return None


def _infer_dietary(recipe_name: str, ingredients: list[str], section_diet: str | None) -> str:
    # Keyword check always wins — catches non-veg recipes inside veg sections
    text = (recipe_name + " " + " ".join(ingredients)).lower()
    for kw in NON_VEG_KEYWORDS:
        if kw in text:
            return "non_vegetarian"
    return section_diet or "vegetarian"


def _infer_cuisine(recipe_name: str, ingredients: list[str]) -> str:
    text = (recipe_name + " " + " ".join(ingredients)).lower()
    if any(w in text for w in ["tandoori", "tikka", "biryani", "naan", "rogan josh", "keema", "masala", "dal", "paratha", "roti", "paneer", "samosa"]):
        return "north_indian"
    if any(w in text for w in ["dosa", "idli", "sambar", "rasam", "appam", "upma", "curry leaves", "coconut chutney", "tamarind"]):
        return "south_indian"
    if any(w in text for w in ["pasta", "pizza", "sandwich", "burger", "wrap", "bento"]):
        return "continental"
    if any(w in text for w in ["quinoa", "soy", "tofu", "miso"]):
        return "fusion"
    if any(w in text for w in ["prawn", "fish", "seafood", "coconut", "basa", "salmon", "surmai"]):
        return "coastal"
    return "north_indian"


def _split_ingredients_method(text: str) -> tuple[list[str], str, str]:
    """
    Split body text into (ingredients_list, method_text, notes).
    Handles 'Ingredients:' and 'Method:' / 'Method(Video):' delimiters.
    """
    ingredients: list[str] = []
    method = ""

    # Normalise
    text = re.sub(r"Method\s*\(Video\)\s*:", "Method:", text, flags=re.IGNORECASE)
    text = re.sub(r"Method\s*\(video\)\s*:", "Method:", text, flags=re.IGNORECASE)

    ing_match = re.search(r"Ingredients\s*[:\-]?\s*\n?", text, re.IGNORECASE)
    meth_match = re.search(r"Method\s*[:\-]?\s*\n?", text, re.IGNORECASE)

    if ing_match and meth_match and ing_match.start() < meth_match.start():
        ing_block = text[ing_match.end():meth_match.start()]
        method = text[meth_match.end():].strip()
    elif ing_match:
        ing_block = text[ing_match.end():]
        method = ""
    else:
        ing_block = text
        method = ""

    # Parse ingredient lines — skip very short or header-like lines
    # Merge continuation lines (lines that don't start with a digit/letter quantity marker)
    raw_lines = [l.strip() for l in ing_block.splitlines() if l.strip()]
    merged: list[str] = []
    for line in raw_lines:
        if re.match(r"^(for\s+\d|serves|notes|garnish|sauce|method|marinade|ingredients)", line, re.IGNORECASE):
            continue
        if len(line) < 2:
            continue
        # Continuation line: starts with lowercase or is very short (split word)
        if merged and re.match(r"^[a-z]", line) and len(line) < 20:
            merged[-1] = merged[-1] + " " + line
        else:
            merged.append(line)
    ingredients = merged

    return ingredients, method[:400], ""  # cap method at 400 chars for description


def _parse_nutrition(text: str) -> dict:
    """Extract calories, protein, carbs, fat from the nutrition header line."""
    # Pattern: one line with 4 numbers, possibly with 'g' suffix
    # e.g. "360 15g 47g 12g"  or  "200"  or  "260 2g 24g 17g"
    nums = re.findall(r"(\d+\.?\d*)\s*g?", text)
    result = {"estimated_calories": None, "protein_g": None, "carbs_g": None, "fat_g": None}
    floats = [float(n) for n in nums if float(n) > 0]
    if len(floats) >= 1:
        result["estimated_calories"] = int(floats[0])
    if len(floats) >= 2:
        result["protein_g"] = floats[1]
    if len(floats) >= 3:
        result["carbs_g"] = floats[2]
    if len(floats) >= 4:
        result["fat_g"] = floats[3]
    return result


def _make_id(section_diet: str, meal_type: str, idx: int) -> str:
    prefix = {"breakfast": "br", "beverage": "bv", "lunch": "lu",
               "evening_snack": "es", "dessert": "de"}.get(meal_type, "rx")
    return f"{prefix}-{idx:03d}"


# ── main parser ──────────────────────────────────────────────────────────────

def parse_pdf(pdf_path: Path) -> list[dict]:
    try:
        import pdfplumber
    except ImportError:
        print("Installing pdfplumber...")
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "pdfplumber", "-q"], check=True)
        import pdfplumber

    print(f"Opening PDF: {pdf_path}")
    recipes: list[dict] = []
    counters: dict[str, int] = {}

    current_section_meal = "lunch"
    current_section_diet: str | None = None
    current_recipe_pages: list[str] = []
    current_recipe_name: str | None = None
    in_recipe = False

    # Nutrition header line regex
    NUT_HEADER = re.compile(r"Calories\s+Protein\s+Carbs?\s+Fats?", re.IGNORECASE)

    def flush_recipe():
        nonlocal current_recipe_name, current_recipe_pages, in_recipe
        if not current_recipe_name or not current_recipe_pages:
            current_recipe_pages = []
            current_recipe_name = None
            in_recipe = False
            return

        full_text = "\n".join(current_recipe_pages)

        # --- Nutrition ---
        nut_match = NUT_HEADER.search(full_text)
        nutrition = {"estimated_calories": None, "protein_g": None, "carbs_g": None, "fat_g": None}
        body_text = full_text

        if nut_match:
            after_header = full_text[nut_match.end():].strip()
            # Next non-empty line(s) are the numbers
            num_lines = []
            for ln in after_header.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                # Stop if we hit Ingredients or another keyword
                if re.match(r"(Ingredients|Method|VIDEO)", ln, re.IGNORECASE):
                    break
                num_lines.append(ln)
                if len(num_lines) == 2:
                    break
            num_text = " ".join(num_lines)
            nutrition = _parse_nutrition(num_text)
            body_text = full_text[nut_match.end():]

        ingredients, method, _ = _split_ingredients_method(body_text)

        # Build description from method first sentence
        description = ""
        if method:
            first_sentence = re.split(r"[.!?\n]", method)[0].strip()
            description = first_sentence[:150] if first_sentence else ""
        if not description and ingredients:
            description = f"{current_recipe_name} with {', '.join(ingredients[:4])}."

        dietary = _infer_dietary(current_recipe_name, ingredients, current_section_diet)
        cuisine = _infer_cuisine(current_recipe_name, ingredients)
        meal_type = current_section_meal

        # Rough prep/cook time heuristics from method text
        prep_time = 10
        cook_time = 20
        time_match = re.search(r"(\d+)\s*[-–]\s*(\d+)\s*min", method or "", re.IGNORECASE)
        if time_match:
            cook_time = int(time_match.group(2))
        marinate_match = re.search(r"(\d+)\s*(hour|hr|min|minute)", method or "", re.IGNORECASE)
        if marinate_match and "hour" in marinate_match.group(2).lower():
            prep_time = int(marinate_match.group(1)) * 60
        elif marinate_match:
            prep_time = int(marinate_match.group(1))

        counters[meal_type] = counters.get(meal_type, 0) + 1
        recipe_id = _make_id(current_section_diet or "", meal_type, counters[meal_type])

        recipe = {
            "id": recipe_id,
            "recipe_name": current_recipe_name.title(),
            "description": description,
            "meal_type": meal_type,
            "cuisine_type": cuisine,
            "dietary_preference": dietary,
            "ingredients": ingredients[:20],  # cap at 20
            "prep_time": min(prep_time, 120),
            "cook_time": min(cook_time, 120),
            "serving_size": "1 serving",
            "estimated_calories": nutrition["estimated_calories"],
            "protein_g": nutrition["protein_g"],
            "carbs_g": nutrition["carbs_g"],
            "fat_g": nutrition["fat_g"],
            "fiber_g": None,
            "source": "9to5fit Recipe Book 4.3",
        }
        recipes.append(recipe)
        print(f"  + [{meal_type}] {recipe['recipe_name']} - {nutrition['estimated_calories']} kcal")

        current_recipe_pages = []
        current_recipe_name = None
        in_recipe = False

    with pdfplumber.open(str(pdf_path)) as pdf:
        print(f"Total pages: {len(pdf.pages)}")
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text()
            if not text:
                continue

            lines = [l.strip() for l in text.splitlines() if l.strip()]
            if not lines:
                continue

            # ── Detect section-only pages ──────────────────────────────────
            # These pages have 1–2 lines and match a section keyword
            top_lines = " ".join(lines[:3]).upper().strip()

            detected_section = None
            for sec_key in SECTION_MAP:
                # Match section at start of page (allow trailing chars like ".")
                if top_lines.startswith(sec_key) and len(lines) <= 4:
                    detected_section = sec_key
                    break

            if detected_section:
                flush_recipe()
                current_section_meal, current_section_diet = SECTION_MAP[detected_section]
                print(f"\n[SECTION] {detected_section} -> meal_type={current_section_meal}, diet={current_section_diet}")
                continue

            # ── Skip intro / TOC pages ────────────────────────────────────
            if any(kw in top_lines for kw in ["HOW TO USE", "CONTENTS", "ITEM NAME", "EXCLUSIVE", "9TO5FIT"]):
                continue

            # ── Detect new recipe start ───────────────────────────────────
            # Recipe pages start with an ALL-CAPS title (1-3 words, no colon)
            # May have "VIDEO" on next line

            # Check if this looks like a recipe title page:
            # first line or first 2 lines are uppercase and don't look like ingredients
            candidate_title = ""
            for i, ln in enumerate(lines[:4]):
                stripped = re.sub(r"\s+", " ", ln)
                # skip nutrition header on this pass
                if NUT_HEADER.match(stripped):
                    break
                if re.match(r"^[A-Z][A-Z\s\-&/\.\']+$", stripped) and len(stripped) > 3:
                    # looks like a title line
                    if stripped not in SECTION_ONLY and stripped not in {"VIDEO", "METHOD", "INGREDIENTS"}:
                        candidate_title += (" " + stripped if candidate_title else stripped)
                else:
                    if candidate_title:
                        break

            candidate_title = candidate_title.strip()

            # Heuristic: a recipe page has a nutrition header OR the candidate title is novel
            has_nutrition = bool(NUT_HEADER.search(text))
            has_ingredients = bool(re.search(r"Ingredients\s*:", text, re.IGNORECASE))

            # ── Quick-snack card: NAME + "<150" or "(10G PROTEIN, 150)" ────────
            if len(lines) <= 3 and candidate_title and not has_nutrition and not has_ingredients:
                # Use the LAST 2-4 digit number in the page (calorie count, not protein)
                all_nums = re.findall(r"(\d{2,4})", text)
                cal = int(all_nums[-1]) if all_nums else None
                if cal and cal < 300:
                    flush_recipe()
                    counters[current_section_meal] = counters.get(current_section_meal, 0) + 1
                    recipe_id = _make_id("", current_section_meal, counters[current_section_meal])
                    snack = {
                        "id": recipe_id,
                        "recipe_name": candidate_title.title(),
                        "description": f"Light snack — {candidate_title.title()}. Under {cal} kcal.",
                        "meal_type": current_section_meal,
                        "cuisine_type": "north_indian",
                        "dietary_preference": _infer_dietary(candidate_title, [], current_section_diet),
                        "ingredients": [],
                        "prep_time": 5,
                        "cook_time": 5,
                        "serving_size": "1 serving",
                        "estimated_calories": cal,
                        "protein_g": None,
                        "carbs_g": None,
                        "fat_g": None,
                        "fiber_g": None,
                        "source": "9to5fit Recipe Book 4.3",
                    }
                    recipes.append(snack)
                    print(f"  + [{current_section_meal}] {snack['recipe_name']} - <{cal} kcal")
                    continue

            if candidate_title and (has_nutrition or has_ingredients):
                # Start a new recipe
                flush_recipe()
                current_recipe_name = candidate_title
                in_recipe = True
                current_recipe_pages = [text]
            elif in_recipe:
                # Continuation page (method split across pages)
                current_recipe_pages.append(text)

    # Flush last recipe
    flush_recipe()

    print(f"\nTotal recipes extracted: {len(recipes)}")
    return recipes


# ── entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Parse 9to5fit recipe book PDF to JSON")
    parser.add_argument("--pdf", type=Path, default=PDF_DEFAULT, help="Path to PDF file")
    parser.add_argument("--out", type=Path, default=OUT_DEFAULT, help="Output JSON path")
    args = parser.parse_args()

    if not args.pdf.exists():
        print(f"ERROR: PDF not found at {args.pdf}")
        sys.exit(1)

    recipes = parse_pdf(args.pdf)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(recipes, f, indent=2, ensure_ascii=False)

    print(f"\nSaved {len(recipes)} recipes → {args.out}")

    # Quick summary
    from collections import Counter
    meal_counts = Counter(r["meal_type"] for r in recipes)
    diet_counts = Counter(r["dietary_preference"] for r in recipes)
    print("\nMeal type breakdown:")
    for k, v in meal_counts.most_common():
        print(f"  {k}: {v}")
    print("\nDietary breakdown:")
    for k, v in diet_counts.most_common():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
