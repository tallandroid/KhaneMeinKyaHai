"""
Pydantic models for daily meal plans and nutrition reports.
"""

from pydantic import BaseModel, Field
from typing import List, Optional


class Course(BaseModel):
    """A single component dish within a meal slot."""
    recipe_name: str
    description: str
    cuisine_type: str
    ingredients: List[str]
    prep_time: int = Field(description="Minutes")
    cook_time: int = Field(description="Minutes")
    estimated_calories: int
    protein_g: float
    carbs_g: float
    fat_g: float
    fiber_g: float = 0.0
    serving_size: str = "1 serving"


class MealSlot(BaseModel):
    """
    A meal slot containing one or more component dishes (courses).

    Top-level macro fields (estimated_calories, protein_g, etc.) are the
    SUM across all courses — computed by the Brain, not the LLM.
    """
    meal_type: str  # breakfast | post_breakfast | lunch | evening_snack | dinner
    courses: List[Course]  # 1–3 component dishes
    # Aggregate fields — sum of all courses
    recipe_name: str           # "Dish A + Dish B" or single name
    description: str
    cuisine_type: str          # primary cuisine of the slot
    ingredients: List[str]     # merged ingredients across courses
    prep_time: int = Field(description="Max prep time across courses, minutes")
    cook_time: int = Field(description="Max cook time across courses, minutes")
    estimated_calories: int    # sum
    protein_g: float           # sum
    carbs_g: float             # sum
    fat_g: float               # sum
    fiber_g: float = 0.0       # sum
    serving_size: str = "1 serving"


class DailyMealPlan(BaseModel):
    """Full-day meal plan across 5 slots."""
    date: str
    user_id: str
    breakfast: MealSlot
    post_breakfast: MealSlot
    lunch: MealSlot
    evening_snack: MealSlot
    dinner: MealSlot

    @property
    def all_slots(self) -> List[MealSlot]:
        return [self.breakfast, self.post_breakfast, self.lunch, self.evening_snack, self.dinner]

    @property
    def total_calories(self) -> int:
        return sum(s.estimated_calories for s in self.all_slots)

    @property
    def total_protein_g(self) -> float:
        return round(sum(s.protein_g for s in self.all_slots), 1)

    @property
    def total_carbs_g(self) -> float:
        return round(sum(s.carbs_g for s in self.all_slots), 1)

    @property
    def total_fat_g(self) -> float:
        return round(sum(s.fat_g for s in self.all_slots), 1)

    @property
    def total_fiber_g(self) -> float:
        return round(sum(s.fiber_g for s in self.all_slots), 1)


class NutritionTargets(BaseModel):
    """Daily macro and micronutrient targets for a user.

    Macro fields are validated by the Dietician agent.
    Micronutrient fields (iron_mg, calcium_mg, vitamin_d_iu, folate_mcg) are
    optional and default to 0.0 — used by archetype logic, not Dietician validation.
    """
    calories: int = 2200
    protein_g: float = 120.0
    carbs_g: float = 250.0
    fat_g: float = 70.0
    fiber_g: float = 30.0
    # Micronutrients — optional, ICMR-NIN 2020 critical markers
    iron_mg: float = 0.0
    calcium_mg: float = 0.0
    vitamin_d_iu: float = 0.0
    folate_mcg: float = 0.0


class NutritionReport(BaseModel):
    """Dietician's assessment of a meal plan."""
    is_approved: bool
    total_calories: int
    target_calories: int
    total_protein_g: float
    target_protein_g: float
    total_carbs_g: float
    target_carbs_g: float
    total_fat_g: float
    target_fat_g: float
    total_fiber_g: float
    issues: List[str] = Field(default_factory=list)
    corrections_applied: Optional[str] = None
    revision_instructions: Optional[str] = None
    dietician_notes: str = ""
