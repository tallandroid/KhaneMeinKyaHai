"""
Archetype model — a first-class schema construct representing a clinically
distinct dietary profile tied to ICMR-NIN 2020 RDA values.

An Archetype is not a User. It is the dietary archetype that a user maps to.
Multiple users in the same household can reference different archetypes
(e.g., adult_male_muscle_gain, toddler_1_3, pregnant_woman).
"""

from __future__ import annotations

from pydantic import BaseModel
from typing import Literal


DietaryPreference = Literal["non_vegetarian", "vegetarian", "vegan", "jain", "sattvic"]
Gender = Literal["male", "female", "any"]
ActivityLevel = Literal["sedentary", "moderately_active", "active"]


class ArchetypeNutritionTargets(BaseModel):
    """
    Daily nutrition targets for an archetype.

    Macro fields share names with NutritionTargets (models/meal_plan.py) so
    the Dietician agent can consume either interchangeably.
    Micronutrient fields are optional — defaulting to 0.0 means "not tracked"
    rather than "zero required", which the Dietician agent ignores.
    """

    # ── Macros ───────────────────────────────────────────────────────────────
    calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float

    # ── Micronutrients (ICMR-NIN 2020 critical markers) ─────────────────────
    iron_mg: float = 0.0       # mg/day — critical for females, pregnancy, teens
    calcium_mg: float = 0.0   # mg/day — elevated for elderly, pregnant, teens
    vitamin_d_iu: float = 0.0  # IU/day — 600 IU general, 800 IU elderly
    folate_mcg: float = 0.0    # µg/day — 570 µg for pregnant (neural tube prevention)


class MealSlotTarget(BaseModel):
    """Per-slot calorie and protein guidance for meal planning prompts."""
    calories_min: int
    calories_max: int
    protein_g_min: float = 0.0


class Archetype(BaseModel):
    """
    A dietary archetype derived from ICMR-NIN 2020 RDA tables and
    clinical guidelines.

    All RDA values are for the Indian reference individual unless noted.
    Source: Nutrient Requirements for Indians — RDA and EAR 2020, ICMR-NIN.
    """

    archetype_id: str
    display_name: str
    age_range: tuple[int, int]       # inclusive, e.g. (30, 40) or (1, 3)
    gender: Gender
    activity_level: ActivityLevel
    health_conditions: list[str]     # [] | ["diabetic"] | ["pcos"] | ["pregnant"] | ["lactating"]
    goals: list[str]                 # ["muscle_gain"] | ["weight_loss"] | ["maintenance"]
    dietary_preference: DietaryPreference

    nutrition_targets: ArchetypeNutritionTargets

    # ── Food guidance ────────────────────────────────────────────────────────
    foods_to_avoid: list[str]        # ingredient-level strings used for recipe filtering
    recommended_foods: list[str]     # ingredient-level strings used for recipe scoring

    # ── Meal slot guidance (passed to Brain agent prompt) ────────────────────
    meal_slot_targets: dict[str, MealSlotTarget]

    archetype_notes: str             # Clinical rationale in plain English
