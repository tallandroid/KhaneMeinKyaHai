"""
API router for the Indian Recipe RAG application
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
import logging

from ..models import (
    Recipe, RecipeSearchRequest, RecipeRecommendationRequest,
    RecipeSearchResponse, RecipeRecommendationResponse
)
from ..services.rag_service import RAGService

logger = logging.getLogger(__name__)

# Global RAG service instance
rag_service = RAGService()

api_router = APIRouter()


async def get_rag_service() -> RAGService:
    """Dependency to get RAG service instance"""
    if not hasattr(rag_service, '_initialized'):
        await rag_service.initialize()
        rag_service._initialized = True
    return rag_service


@api_router.post("/search", response_model=RecipeSearchResponse)
async def search_recipes(
    request: RecipeSearchRequest,
    service: RAGService = Depends(get_rag_service)
):
    """
    Search for recipes based on query and filters
    
    - **query**: Natural language search query
    - **cuisine_type**: Filter by cuisine type (optional)
    - **meal_type**: Filter by meal type (optional)
    - **dietary_preference**: Filter by dietary preference (optional)
    - **limit**: Maximum number of results (default: 10)
    """
    try:
        result = await service.search_recipes(request)
        return result
        
    except Exception as e:
        logger.error(f"❌ Search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/recommend", response_model=RecipeRecommendationResponse)
async def get_recommendations(
    request: RecipeRecommendationRequest,
    service: RAGService = Depends(get_rag_service)
):
    """
    Get personalized recipe recommendations
    
    - **context**: Current context or occasion
    - **user_preferences**: User preferences and history
    - **dietary_restrictions**: List of dietary restrictions (optional)
    - **available_ingredients**: Available ingredients (optional)
    - **time_constraint**: Time constraint in minutes (optional)
    - **limit**: Maximum number of recommendations (default: 5)
    """
    try:
        result = await service.get_recommendations(request)
        return result
        
    except Exception as e:
        logger.error(f"❌ Recommendation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/recipes/{recipe_id}", response_model=Recipe)
async def get_recipe(
    recipe_id: str,
    service: RAGService = Depends(get_rag_service)
):
    """
    Get a specific recipe by ID
    
    - **recipe_id**: Unique identifier for the recipe
    """
    try:
        recipe = await service.get_recipe_by_id(recipe_id)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")
        
        return recipe
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Failed to get recipe {recipe_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/recipes", response_model=dict)
async def add_recipe(
    recipe: Recipe,
    service: RAGService = Depends(get_rag_service)
):
    """
    Add a new recipe to the database
    
    - **recipe**: Complete recipe object with all required fields
    """
    try:
        await service.add_recipe(recipe)
        return {"message": f"Recipe '{recipe.name}' added successfully", "id": recipe.id}
        
    except Exception as e:
        logger.error(f"❌ Failed to add recipe: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.post("/recipes/batch", response_model=dict)
async def add_recipes_batch(
    recipes: List[Recipe],
    service: RAGService = Depends(get_rag_service)
):
    """
    Add multiple recipes in batch
    
    - **recipes**: List of recipe objects
    """
    try:
        await service.add_recipes_batch(recipes)
        return {
            "message": f"Successfully added {len(recipes)} recipes",
            "count": len(recipes)
        }
        
    except Exception as e:
        logger.error(f"❌ Failed to add recipe batch: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/status")
async def get_status(service: RAGService = Depends(get_rag_service)):
    """
    Get system status and statistics
    """
    try:
        status = await service.get_service_status()
        return status
        
    except Exception as e:
        logger.error(f"❌ Failed to get status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@api_router.get("/cuisine-types")
async def get_cuisine_types():
    """
    Get available Indian cuisine types
    """
    from ..models import CuisineType
    return {
        "cuisine_types": [cuisine.value for cuisine in CuisineType],
        "descriptions": {
            "north_indian": "Rich gravies, wheat-based breads, dairy products",
            "south_indian": "Rice-based, coconut, fermented foods, spices",
            "maharashtrian": "Sweet and spicy combinations, peanuts, jaggery",
            "gujarati": "Sweet vegetarian dishes, steamed preparations",
            "bengali": "Fish, rice, sweets, subtle flavors",
            "punjabi": "Rich, creamy, tandoor cooking, butter",
            "rajasthani": "Dry preparations, dal-baati, sweets",
            "kerala": "Coconut, seafood, spices, appam",
            "tamil": "Tangy flavors, rice, sambar, rasam",
            "andhra": "Spicy, pickle-style preparations, rice",
            "kashmiri": "Aromatic spices, lamb, rice dishes",
            "coastal": "Seafood, coconut, tropical ingredients"
        }
    }


@api_router.get("/dietary-preferences")
async def get_dietary_preferences():
    """
    Get available dietary preferences
    """
    from ..models import DietaryPreference
    return {
        "dietary_preferences": [pref.value for pref in DietaryPreference],
        "descriptions": {
            "vegetarian": "No meat, fish, or poultry",
            "vegan": "No animal products",
            "non_vegetarian": "Includes meat, fish, or poultry",
            "jain": "No root vegetables, strict vegetarian",
            "gluten_free": "No wheat, barley, rye, or gluten"
        }
    }


@api_router.get("/meal-types")
async def get_meal_types():
    """
    Get available meal types
    """
    from ..models import MealType
    return {
        "meal_types": [meal.value for meal in MealType],
        "descriptions": {
            "breakfast": "Morning meals, light and energizing",
            "lunch": "Midday meals, balanced and filling",
            "dinner": "Evening meals, can be heavier",
            "snack": "Light bites between meals",
            "dessert": "Sweet dishes and treats",
            "beverage": "Drinks, teas, lassis"
        }
    }
