"""
Data models for the Indian Recipe RAG application
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum


class CuisineType(str, Enum):
    """Indian cuisine types/archetypes"""
    NORTH_INDIAN = "north_indian"
    SOUTH_INDIAN = "south_indian"
    MAHARASHTRIAN = "maharashtrian"
    GUJARATI = "gujarati"
    BENGALI = "bengali"
    PUNJABI = "punjabi"
    RAJASTHANI = "rajasthani"
    KERALA = "kerala"
    TAMIL = "tamil"
    ANDHRA = "andhra"
    KASHMIRI = "kashmiri"
    COASTAL = "coastal"


class DietaryPreference(str, Enum):
    """Dietary preferences"""
    VEGETARIAN = "vegetarian"
    VEGAN = "vegan"
    NON_VEGETARIAN = "non_vegetarian"
    JAIN = "jain"
    GLUTEN_FREE = "gluten_free"


class MealType(str, Enum):
    """Types of meals"""
    BREAKFAST = "breakfast"
    LUNCH = "lunch"
    DINNER = "dinner"
    SNACK = "snack"
    DESSERT = "dessert"
    BEVERAGE = "beverage"


class Recipe(BaseModel):
    """Recipe data model"""
    id: str
    name: str
    description: str
    cuisine_type: CuisineType
    meal_type: MealType
    dietary_preference: DietaryPreference
    ingredients: List[str]
    instructions: List[str]
    prep_time: int = Field(..., description="Preparation time in minutes")
    cook_time: int = Field(..., description="Cooking time in minutes")
    servings: int = Field(..., description="Number of servings")
    difficulty: str = Field(..., description="Easy, Medium, or Hard")
    tags: List[str] = Field(default_factory=list)
    nutrition_info: Optional[Dict[str, Any]] = None
    image_url: Optional[str] = None


class RecipeSearchRequest(BaseModel):
    """Request model for recipe search"""
    query: str = Field(..., description="Search query or description")
    cuisine_type: Optional[CuisineType] = None
    meal_type: Optional[MealType] = None
    dietary_preference: Optional[DietaryPreference] = None
    ingredients: Optional[List[str]] = None
    max_prep_time: Optional[int] = None
    max_cook_time: Optional[int] = None
    difficulty: Optional[str] = None
    limit: int = Field(default=10, le=50, description="Maximum number of results")


class RecipeRecommendationRequest(BaseModel):
    """Request model for recipe recommendations"""
    user_preferences: Dict[str, Any] = Field(..., description="User preferences and history")
    context: str = Field(..., description="Current context or occasion")
    dietary_restrictions: Optional[List[str]] = None
    available_ingredients: Optional[List[str]] = None
    time_constraint: Optional[int] = None  # in minutes
    cuisine_preference: Optional[CuisineType] = None
    limit: int = Field(default=5, le=20, description="Maximum number of recommendations")


class RecipeSearchResponse(BaseModel):
    """Response model for recipe search"""
    recipes: List[Recipe]
    total_count: int
    query_used: str
    search_time: float


class RecipeRecommendationResponse(BaseModel):
    """Response model for recipe recommendations"""
    recommendations: List[Recipe]
    reasoning: str = Field(..., description="Explanation for the recommendations")
    confidence_score: float = Field(..., ge=0, le=1, description="Confidence in recommendations")
    alternative_suggestions: Optional[List[str]] = None


class QueryTransformation(BaseModel):
    """Model for query transformation"""
    original_query: str
    transformed_query: str
    extracted_entities: Dict[str, List[str]]
    intent: str
    confidence: float


class EmbeddingDocument(BaseModel):
    """Document model for vector embeddings"""
    id: str
    content: str
    metadata: Dict[str, Any]
    embedding: Optional[List[float]] = None
