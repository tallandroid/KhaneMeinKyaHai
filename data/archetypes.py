"""
Predefined dietary archetypes based on ICMR-NIN 2020 RDA tables.

Sources:
  - Nutrient Requirements for Indians: RDA and EAR 2020, ICMR-NIN Hyderabad
  - Revised Short Summary 2024 (nin.res.in/rdabook/brief_note.pdf)
  - NIN Dietary Guidelines for Indians 2024

Ten archetypes cover the primary Indian family demographic spectrum.
Each archetype encodes caloric targets, macro and micronutrient RDAs,
food avoidance rules, and per-meal-slot calorie guidance.

Reference body weights used (ICMR-NIN 2020):
  Adult male: 65 kg | Adult female: 55 kg | Elderly: 60 kg
"""

from models.archetype import Archetype, ArchetypeNutritionTargets, MealSlotTarget

# ─────────────────────────────────────────────────────────────────────────────
# 1. Adult Male — Muscle Gain (moderately active, 30–40y)
# ─────────────────────────────────────────────────────────────────────────────
ADULT_MALE_MUSCLE_GAIN = Archetype(
    archetype_id="adult_male_muscle_gain",
    display_name="Adult Male — Muscle Gain (30–40y)",
    age_range=(30, 40),
    gender="male",
    activity_level="moderately_active",
    health_conditions=[],
    goals=["muscle_gain", "weight_maintenance"],
    dietary_preference="non_vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: moderately active male 2710 kcal; protein boosted for muscle gain
        calories=2710,
        protein_g=120.0,   # 1.6–1.8 g/kg for muscle gain (65 kg ref)
        carbs_g=300.0,
        fat_g=75.0,
        fiber_g=30.0,
        iron_mg=19.0,
        calcium_mg=1000.0,
        vitamin_d_iu=600.0,
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "white bread", "maida", "refined flour",
        "sugary beverages", "carbonated drinks",
        "ultra-processed snacks", "packaged chips",
        "alcohol",
    ],
    recommended_foods=[
        "chicken breast", "eggs", "paneer", "soya chunks",
        "moong dal", "chana", "rajma", "curd", "Greek yogurt",
        "peanuts", "almonds", "oats", "brown rice", "sweet potato",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=450, calories_max=600, protein_g_min=25.0),
        "post_breakfast": MealSlotTarget(calories_min=150, calories_max=250, protein_g_min=15.0),
        "lunch":          MealSlotTarget(calories_min=600, calories_max=800, protein_g_min=35.0),
        "evening_snack":  MealSlotTarget(calories_min=150, calories_max=250, protein_g_min=15.0),
        "dinner":         MealSlotTarget(calories_min=500, calories_max=700, protein_g_min=30.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020 moderately active adult male requires 2710 kcal. "
        "Protein target elevated above RDA (54 g) to 1.6–1.8 g/kg for muscle synthesis. "
        "Iron 19 mg accounts for sweat losses. Key: prioritise leucine-rich sources "
        "(eggs, chicken, soya chunks, paneer) at each meal."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 2. Adult Female — Weight Maintenance (moderately active, 30–40y)
# ─────────────────────────────────────────────────────────────────────────────
ADULT_FEMALE_MAINTENANCE = Archetype(
    archetype_id="adult_female_maintenance",
    display_name="Adult Female — Weight Maintenance (30–40y)",
    age_range=(30, 40),
    gender="female",
    activity_level="moderately_active",
    health_conditions=[],
    goals=["weight_maintenance"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: moderately active female 2130 kcal
        calories=2130,
        protein_g=55.0,   # 0.83 g/kg × 55 kg ref = ~46 g; 55 g for satiety
        carbs_g=240.0,
        fat_g=65.0,
        fiber_g=30.0,
        iron_mg=29.0,     # Highest ICMR RDA — menstrual losses + low bioavailability
        calcium_mg=1000.0,
        vitamin_d_iu=600.0,
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "tea with meals",   # inhibits iron absorption
        "coffee with meals",
        "excess sugar", "mithai",
        "high-sodium pickles", "papad in excess",
        "maida products", "refined flour",
    ],
    recommended_foods=[
        "spinach", "palak", "methi", "ragi",
        "curd", "paneer", "moong dal",
        "amla", "beetroot", "banana",
        "sesame seeds", "til", "dates",
        "fortified atta", "oats", "bajra",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=380, calories_max=520, protein_g_min=15.0),
        "post_breakfast": MealSlotTarget(calories_min=120, calories_max=220, protein_g_min=8.0),
        "lunch":          MealSlotTarget(calories_min=520, calories_max=680, protein_g_min=18.0),
        "evening_snack":  MealSlotTarget(calories_min=120, calories_max=220, protein_g_min=8.0),
        "dinner":         MealSlotTarget(calories_min=420, calories_max=580, protein_g_min=15.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: moderately active adult female 2130 kcal, protein 0.83 g/kg. "
        "Iron 29 mg/day is among the highest globally due to menstrual losses and low "
        "bioavailability from plant-based Indian diets. Consume vitamin C (amla, lemon) "
        "with iron-rich foods; avoid tea/coffee within 1 hour of meals."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 3. Toddler (1–3 years)
# ─────────────────────────────────────────────────────────────────────────────
TODDLER_1_3 = Archetype(
    archetype_id="toddler_1_3",
    display_name="Toddler (1–3 years)",
    age_range=(1, 3),
    gender="any",
    activity_level="active",  # toddlers are naturally active
    health_conditions=[],
    goals=["healthy_growth"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: 1–3y 1060 kcal
        calories=1060,
        protein_g=16.0,   # 12.5–16 g/day for 1–3y
        carbs_g=130.0,
        fat_g=35.0,
        fiber_g=10.0,     # lower fibre — gut development
        iron_mg=8.0,
        calcium_mg=500.0,
        vitamin_d_iu=400.0,
        folate_mcg=80.0,
    ),
    foods_to_avoid=[
        "honey",           # botulism risk under 12 months; cautious until 2y
        "whole nuts",      # choking hazard — use nut powder/paste only
        "hard raw vegetables",
        "large seeds",
        "excess salt",
        "excess sugar",
        "ultra-processed biscuits",
        "carbonated drinks",
        "jaggery in excess",
        "spicy food",
    ],
    recommended_foods=[
        "ragi", "moong dal", "soft idli",
        "mashed banana", "curd", "sweet potato",
        "cooked carrot", "soft roti with ghee",
        "paneer (soft)", "vegetable upma",
        "nut powder (almond, walnut)",
        "cooked egg (well done)", "dalia",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=200, calories_max=300, protein_g_min=5.0),
        "post_breakfast": MealSlotTarget(calories_min=80,  calories_max=150, protein_g_min=3.0),
        "lunch":          MealSlotTarget(calories_min=250, calories_max=380, protein_g_min=6.0),
        "evening_snack":  MealSlotTarget(calories_min=80,  calories_max=150, protein_g_min=3.0),
        "dinner":         MealSlotTarget(calories_min=200, calories_max=300, protein_g_min=5.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: 1–3y 1060 kcal, 12.5 g protein. "
        "3 meals + 2–3 snacks daily; textures must be soft, mashed, or finely chopped. "
        "Whole nuts are a choking hazard — use nut powders only. "
        "Honey contraindicated under 12 months due to botulism risk. "
        "Portions: 1–3 tablespoons per food per sitting."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 4. Pregnant Woman (2nd–3rd trimester)
# ─────────────────────────────────────────────────────────────────────────────
PREGNANT_WOMAN = Archetype(
    archetype_id="pregnant_woman",
    display_name="Pregnant Woman (2nd–3rd Trimester)",
    age_range=(20, 40),
    gender="female",
    activity_level="sedentary",
    health_conditions=["pregnant"],
    goals=["healthy_pregnancy", "fetal_growth"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: base 1660 + 350 kcal (2nd/3rd trimester) = ~2010 kcal
        calories=2010,
        protein_g=68.0,   # base 46 g + 22 g (3rd trimester)
        carbs_g=250.0,
        fat_g=65.0,
        fiber_g=30.0,
        iron_mg=27.0,
        calcium_mg=1000.0,
        vitamin_d_iu=600.0,
        folate_mcg=570.0,  # Neural tube defect prevention — critical
    ),
    foods_to_avoid=[
        "raw papaya",        # uterotonic — strong avoid
        "semi-ripe papaya",
        "raw pineapple",     # bromelain concerns
        "unpasteurised milk",
        "raw eggs",
        "undercooked meat",
        "high-mercury fish", # shark, swordfish, king mackerel
        "caffeine in excess",  # >200 mg/day
        "alcohol",
        "excess vitamin A supplements",
    ],
    recommended_foods=[
        "spinach",       # folate + iron
        "methi",         # folate + iron
        "ragi",          # calcium
        "lentils", "dal",
        "curd", "milk", "paneer",
        "dates", "almonds", "walnuts",
        "pomegranate",
        "fortified atta",
        "rohu fish", "katla fish",  # DHA, low mercury
        "gond laddoo",   # traditional recovery food
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=400, calories_max=520, protein_g_min=18.0),
        "post_breakfast": MealSlotTarget(calories_min=150, calories_max=250, protein_g_min=8.0),
        "lunch":          MealSlotTarget(calories_min=500, calories_max=650, protein_g_min=22.0),
        "evening_snack":  MealSlotTarget(calories_min=150, calories_max=250, protein_g_min=8.0),
        "dinner":         MealSlotTarget(calories_min=450, calories_max=580, protein_g_min=18.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: pregnant female requires base 1660 + 350 kcal = ~2010 kcal; "
        "protein up to 68 g/day in 3rd trimester. "
        "Folate 570 µg/day — critical for neural tube development. "
        "Iron 27 mg/day; India's National Iron+ Initiative prescribes 100 mg elemental "
        "iron + 500 µg folic acid daily from 2nd trimester. "
        "Raw papaya is CONTRAINDICATED (uterotonic properties)."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 5. Elderly (60+ years)
# ─────────────────────────────────────────────────────────────────────────────
ELDERLY_60_PLUS = Archetype(
    archetype_id="elderly_60_plus",
    display_name="Elderly (60+ years)",
    age_range=(60, 90),
    gender="any",
    activity_level="sedentary",
    health_conditions=[],
    goals=["healthy_ageing", "sarcopenia_prevention"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: sedentary elderly male ~1900-2010 kcal; female ~1520-1590 kcal
        # Using midpoint for "any" gender
        calories=1750,
        protein_g=60.0,   # ESPEN recommends 1.0–1.2 g/kg to combat sarcopenia
        carbs_g=210.0,
        fat_g=55.0,
        fiber_g=25.0,
        iron_mg=14.0,
        calcium_mg=1200.0, # Higher than younger adults — bone loss prevention
        vitamin_d_iu=800.0, # Higher than younger adults — falls prevention
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "excess salt",
        "deep-fried foods",
        "hard-to-chew foods",
        "raw salads",      # if digestive issues
        "excess tea", "excess coffee",  # impairs calcium and iron absorption
        "refined sugar",
        "excess maida",
        "alcohol",
    ],
    recommended_foods=[
        "ragi", "moong dal", "soft idli",
        "curd", "paneer", "til laddoo",
        "haldi doodh", "banana", "papaya",
        "soft scrambled eggs",
        "vegetable soup", "khichdi",
        "sesame seeds", "badam milk",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=300, calories_max=450, protein_g_min=12.0),
        "post_breakfast": MealSlotTarget(calories_min=100, calories_max=200, protein_g_min=5.0),
        "lunch":          MealSlotTarget(calories_min=420, calories_max=560, protein_g_min=18.0),
        "evening_snack":  MealSlotTarget(calories_min=100, calories_max=200, protein_g_min=5.0),
        "dinner":         MealSlotTarget(calories_min=380, calories_max=500, protein_g_min=15.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: elderly caloric needs reduced ~100 kcal/decade from adult baseline. "
        "Calcium 1200 mg/day and vitamin D 800 IU/day — both higher than younger adults "
        "for bone health and fall prevention. "
        "ESPEN recommends protein 1.0–1.2 g/kg/day to combat sarcopenia. "
        "All food textures must be soft; avoid hard-to-chew or hard-to-digest items."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 6. Teenager Male (16–18 years)
# ─────────────────────────────────────────────────────────────────────────────
TEENAGER_MALE = Archetype(
    archetype_id="teenager_male",
    display_name="Teenager — Male (16–18y)",
    age_range=(16, 18),
    gender="male",
    activity_level="active",
    health_conditions=[],
    goals=["healthy_growth", "bone_development"],
    dietary_preference="non_vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: teenage male 16–18y 3320 kcal — highest of any demographic
        calories=3320,
        protein_g=55.0,
        carbs_g=420.0,
        fat_g=92.0,
        fiber_g=35.0,
        iron_mg=32.0,     # High — rapid growth + haemoglobin expansion
        calcium_mg=1050.0, # Peak bone mass acquisition
        vitamin_d_iu=600.0,
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "carbonated beverages",   # impair calcium absorption
        "packaged chips",
        "maida junk food",
        "sugary biscuits",
        "excess tea", "excess coffee",
    ],
    recommended_foods=[
        "ragi", "spinach", "paneer", "eggs",
        "sprouted moong", "bajra roti",
        "rajma", "curd", "almonds",
        "amla", "chicken", "fish",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=600, calories_max=800, protein_g_min=18.0),
        "post_breakfast": MealSlotTarget(calories_min=250, calories_max=400, protein_g_min=10.0),
        "lunch":          MealSlotTarget(calories_min=800, calories_max=1050, protein_g_min=20.0),
        "evening_snack":  MealSlotTarget(calories_min=250, calories_max=400, protein_g_min=10.0),
        "dinner":         MealSlotTarget(calories_min=650, calories_max=900, protein_g_min=18.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: teenage male 16–18y requires 3320 kcal — highest caloric RDA. "
        "Calcium 1050 mg/day for peak bone mass; iron 32 mg for rapid growth. "
        "Avoid carbonated beverages which impair calcium absorption. "
        "Prioritise calcium-rich (ragi, curd, paneer) and iron-rich (spinach, bajra) foods."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 7. Teenager Female (16–18 years)
# ─────────────────────────────────────────────────────────────────────────────
TEENAGER_FEMALE = Archetype(
    archetype_id="teenager_female",
    display_name="Teenager — Female (16–18y)",
    age_range=(16, 18),
    gender="female",
    activity_level="active",
    health_conditions=[],
    goals=["healthy_growth", "bone_development"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: teenage female 16–18y 2500 kcal
        calories=2500,
        protein_g=46.0,
        carbs_g=310.0,
        fat_g=70.0,
        fiber_g=32.0,
        iron_mg=32.0,     # Highest ICMR RDA — menstruation + growth
        calcium_mg=1050.0,
        vitamin_d_iu=600.0,
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "carbonated beverages",
        "packaged chips", "maida junk food",
        "sugary biscuits",
        "excess tea", "excess coffee",
        "crash dieting foods",
    ],
    recommended_foods=[
        "ragi", "spinach", "paneer",
        "sprouted moong", "bajra roti",
        "rajma", "curd", "almonds",
        "amla", "dates",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=480, calories_max=650, protein_g_min=14.0),
        "post_breakfast": MealSlotTarget(calories_min=180, calories_max=300, protein_g_min=8.0),
        "lunch":          MealSlotTarget(calories_min=650, calories_max=850, protein_g_min=16.0),
        "evening_snack":  MealSlotTarget(calories_min=180, calories_max=300, protein_g_min=8.0),
        "dinner":         MealSlotTarget(calories_min=550, calories_max=720, protein_g_min=14.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: teenage female 16–18y requires 2500 kcal, iron 30–32 mg/day "
        "— among the highest RDAs for any demographic. "
        "Calcium 1050 mg for peak bone mass accumulation. "
        "Iron-rich foods (spinach, ragi, bajra, rajma) with vitamin C for absorption."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 8. Diabetic Adult (30–60 years)
# ─────────────────────────────────────────────────────────────────────────────
DIABETIC_ADULT = Archetype(
    archetype_id="diabetic_adult",
    display_name="Diabetic Adult (30–60y)",
    age_range=(30, 60),
    gender="any",
    activity_level="moderately_active",
    health_conditions=["type2_diabetes"],
    goals=["blood_sugar_control", "weight_management"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020 sedentary adult; emphasis on complex carbs + high fibre
        calories=2000,
        protein_g=65.0,
        carbs_g=240.0,   # minimum 130 g; complex carbs only
        fat_g=55.0,
        fiber_g=35.0,    # 30–35 g/2000 kcal per ADA/ICMR guidelines
        iron_mg=19.0,
        calcium_mg=1000.0,
        vitamin_d_iu=600.0,
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "white rice",        # GI 73 — spike risk
        "maida", "refined flour",
        "white bread",
        "sugary sweets", "mithai",
        "potato in excess",
        "fruit juice",       # removes fibre, spikes sugar
        "packaged cereals",
        "sugary beverages",
        "deep-fried snacks",
    ],
    recommended_foods=[
        "moong dal",    # GI 25–35
        "chana dal",    # low GI
        "rajma",        # GI 29
        "barley",       # GI 25
        "oats",         # GI 55
        "bajra", "ragi",   # GI 35
        "whole wheat chapati",  # GI 52
        "bitter gourd", "karela",
        "methi", "fenugreek seeds",
        "curd", "buttermilk",
        "guava", "jamun",
        "flaxseeds", "walnuts",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=350, calories_max=480, protein_g_min=15.0),
        "post_breakfast": MealSlotTarget(calories_min=100, calories_max=180, protein_g_min=7.0),
        "lunch":          MealSlotTarget(calories_min=480, calories_max=620, protein_g_min=20.0),
        "evening_snack":  MealSlotTarget(calories_min=100, calories_max=180, protein_g_min=7.0),
        "dinner":         MealSlotTarget(calories_min=420, calories_max=580, protein_g_min=18.0),
    },
    archetype_notes=(
        "Clinical guidelines for Type 2 Diabetes (ICMR + ADA adaptation). "
        "Emphasise low-GI foods (GI ≤55): moong/chana/rajma dal, bajra, ragi, oats. "
        "Fibre target 30–35 g/day to slow glucose absorption. "
        "Karela and methi seeds have clinical evidence for insulin sensitisation. "
        "Avoid white rice (GI 73), maida, and fruit juices."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 9. Lactating Mother (0–6 months postpartum)
# ─────────────────────────────────────────────────────────────────────────────
LACTATING_MOTHER = Archetype(
    archetype_id="lactating_mother",
    display_name="Lactating Mother (0–6 months)",
    age_range=(20, 40),
    gender="female",
    activity_level="sedentary",
    health_conditions=["lactating"],
    goals=["milk_supply", "postpartum_recovery"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # ICMR-NIN 2020: base 1660 + 600 kcal (0–6 months lactation) = ~2260 kcal
        calories=2260,
        protein_g=63.0,   # base 46 g + 17 g = 63 g (0–6 months)
        carbs_g=280.0,
        fat_g=70.0,
        fiber_g=30.0,
        iron_mg=21.0,
        calcium_mg=1200.0, # Elevated — breast milk calcium demand
        vitamin_d_iu=600.0,
        folate_mcg=350.0,
    ),
    foods_to_avoid=[
        "excess caffeine",
        "alcohol",
        "peppermint",      # may reduce milk supply
        "parsley in excess",  # may reduce milk supply
        "very spicy food",   # can cause infant colic
        "deep-fried foods",
    ],
    recommended_foods=[
        "methi", "fenugreek seeds",    # galactagogue — RCT evidence
        "shatavari",                    # galactagogue — RCT evidence for prolactin
        "ajwain", "carom seeds",
        "garlic",
        "gond laddoo", "dink laddoo",  # energy + recovery
        "ragi porridge",
        "palak", "spinach",
        "dalia", "broken wheat",
        "badam milk",
        "til laddoo",                   # 975 mg calcium/100g
        "sesame seeds",
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=430, calories_max=580, protein_g_min=16.0),
        "post_breakfast": MealSlotTarget(calories_min=150, calories_max=280, protein_g_min=8.0),
        "lunch":          MealSlotTarget(calories_min=580, calories_max=730, protein_g_min=22.0),
        "evening_snack":  MealSlotTarget(calories_min=150, calories_max=280, protein_g_min=8.0),
        "dinner":         MealSlotTarget(calories_min=500, calories_max=650, protein_g_min=18.0),
    },
    archetype_notes=(
        "ICMR-NIN 2020: lactating mother (0–6 months) requires base 1660 + 600 = 2260 kcal; "
        "protein 63 g/day; calcium elevated to 1200 mg for breast milk synthesis. "
        "Traditional Indian galactagogues with clinical evidence: "
        "methi/fenugreek (RCT for milk supply), shatavari (RCT for prolactin). "
        "Til laddoo provides ~975 mg calcium/100 g. "
        "Avoid peppermint and parsley (may reduce milk supply), spicy foods (infant colic)."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# 10. PCOS Management (adult female)
# ─────────────────────────────────────────────────────────────────────────────
PCOS_MANAGEMENT = Archetype(
    archetype_id="pcos_management",
    display_name="PCOS Management (Adult Female)",
    age_range=(18, 45),
    gender="female",
    activity_level="moderately_active",
    health_conditions=["pcos"],
    goals=["hormone_balance", "insulin_resistance_management", "weight_management"],
    dietary_preference="vegetarian",
    nutrition_targets=ArchetypeNutritionTargets(
        # Clinical guidelines (no ICMR-specific PCOS RDA exists)
        # 1500–1800 kcal maintenance; elevated protein for insulin resistance
        calories=1650,
        protein_g=90.0,   # 80–100 g/day — combats insulin resistance
        carbs_g=180.0,    # restricted, low-GI only
        fat_g=55.0,
        fiber_g=38.0,     # 30–40 g/day target
        iron_mg=29.0,
        calcium_mg=1000.0,
        vitamin_d_iu=600.0,  # Many PCOS women are vitamin D deficient
        folate_mcg=220.0,
    ),
    foods_to_avoid=[
        "white rice",
        "maida", "refined flour",
        "white bread",
        "sugary sweets",
        "deep-fried snacks",
        "processed foods with trans fats",
        "excess dairy",    # may worsen acne via IGF-1 (debated — use moderately)
        "packaged juices",
        "carbonated beverages",
    ],
    recommended_foods=[
        "bajra", "jowar",
        "moong dal cheela",
        "ragi dosa",
        "flaxseeds", "alsi",   # omega-3 + lignans for hormone balance
        "walnuts",
        "spinach", "methi",
        "turmeric", "cinnamon", "ginger",   # anti-inflammatory
        "fenugreek", "methi seeds",          # insulin sensitiser
        "sprouted chana",
        "curd", "buttermilk",
        "jamun",               # low GI, insulin support
    ],
    meal_slot_targets={
        "breakfast":      MealSlotTarget(calories_min=320, calories_max=440, protein_g_min=22.0),
        "post_breakfast": MealSlotTarget(calories_min=100, calories_max=200, protein_g_min=10.0),
        "lunch":          MealSlotTarget(calories_min=430, calories_max=560, protein_g_min=28.0),
        "evening_snack":  MealSlotTarget(calories_min=100, calories_max=200, protein_g_min=10.0),
        "dinner":         MealSlotTarget(calories_min=380, calories_max=500, protein_g_min=22.0),
    },
    archetype_notes=(
        "Clinical PCOS guidelines (no specific ICMR-NIN RDA). "
        "Protein elevated to 80–100 g/day to combat insulin resistance. "
        "Fibre 30–40 g/day. Omega-3 (flaxseeds, walnuts) and anti-inflammatory spices "
        "(turmeric, cinnamon, fenugreek) are key. "
        "Low-GI carbs only: bajra (GI ~55), ragi (GI 35), moong dal (GI 25–35). "
        "Vitamin D deficiency common in PCOS — ensure 600+ IU/day."
    ),
)

# ─────────────────────────────────────────────────────────────────────────────
# Registry
# ─────────────────────────────────────────────────────────────────────────────
ARCHETYPES: dict[str, Archetype] = {
    a.archetype_id: a
    for a in [
        ADULT_MALE_MUSCLE_GAIN,
        ADULT_FEMALE_MAINTENANCE,
        TODDLER_1_3,
        PREGNANT_WOMAN,
        ELDERLY_60_PLUS,
        TEENAGER_MALE,
        TEENAGER_FEMALE,
        DIABETIC_ADULT,
        LACTATING_MOTHER,
        PCOS_MANAGEMENT,
    ]
}


def get_archetype(archetype_id: str) -> Archetype:
    """Return archetype by ID. Raises KeyError for unknown IDs."""
    if archetype_id not in ARCHETYPES:
        raise KeyError(
            f"Unknown archetype '{archetype_id}'. "
            f"Available: {list(ARCHETYPES.keys())}"
        )
    return ARCHETYPES[archetype_id]


def list_archetypes() -> list[Archetype]:
    """Return all predefined archetypes."""
    return list(ARCHETYPES.values())
