"""
LLM service for query transformation and recipe recommendation generation
"""

import openai
from typing import List, Dict, Any, Optional
import os
import json
import logging
from ..models import QueryTransformation, Recipe, RecipeRecommendationRequest

logger = logging.getLogger(__name__)


class LLMService:
    """Service for LLM integration using OpenAI API"""
    
    def __init__(self):
        self.client = None
        self.model_name = os.getenv("LLM_MODEL", "gpt-3.5-turbo")
        self.max_tokens = int(os.getenv("MAX_TOKENS", "500"))
        self.temperature = float(os.getenv("TEMPERATURE", "0.7"))
    
    async def initialize(self):
        """Initialize the OpenAI client"""
        try:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY environment variable not set")
            
            openai.api_key = api_key
            self.client = openai.OpenAI(api_key=api_key)
            
            logger.info(f"✅ LLM service initialized with model: {self.model_name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize LLM service: {e}")
            raise
    
    async def transform_query(self, user_query: str) -> QueryTransformation:
        """Transform user query for better search"""
        try:
            system_prompt = """You are an expert in Indian cuisine and food search. 
            Transform user queries to improve recipe search results.
            Extract cuisine types, ingredients, meal types, dietary preferences, and cooking methods.
            
            Return a JSON response with:
            - transformed_query: Enhanced search query
            - extracted_entities: Dictionary with cuisine_types, ingredients, meal_types, dietary_preferences, cooking_methods
            - intent: The user's main intent (search, recommendation, specific_recipe, etc.)
            - confidence: Confidence score (0-1)
            """
            
            user_prompt = f"""
            Transform this query for Indian recipe search: "{user_query}"
            
            Consider:
            - Indian cuisine archetypes (North Indian, South Indian, Gujarati, Bengali, etc.)
            - Common Indian ingredients (turmeric, cumin, garam masala, etc.)
            - Meal types (breakfast, lunch, dinner, snacks, desserts)
            - Dietary preferences (vegetarian, vegan, jain, etc.)
            - Cooking methods (tandoor, pressure cooker, pan-fried, etc.)
            
            Return only valid JSON.
            """
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            
            # Parse the response
            response_content = response.choices[0].message.content
            result = json.loads(response_content)
            
            return QueryTransformation(
                original_query=user_query,
                transformed_query=result.get("transformed_query", user_query),
                extracted_entities=result.get("extracted_entities", {}),
                intent=result.get("intent", "search"),
                confidence=result.get("confidence", 0.5)
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to transform query: {e}")
            # Return a fallback transformation
            return QueryTransformation(
                original_query=user_query,
                transformed_query=user_query,
                extracted_entities={},
                intent="search",
                confidence=0.3
            )
    
    async def generate_recommendations(
        self,
        request: RecipeRecommendationRequest,
        similar_recipes: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate personalized recipe recommendations with reasoning"""
        try:
            # Prepare recipe summaries
            recipe_summaries = []
            for recipe in similar_recipes[:10]:  # Limit for context
                metadata = recipe.get("metadata", {})
                recipe_summaries.append({
                    "name": metadata.get("name", ""),
                    "cuisine": metadata.get("cuisine_type", ""),
                    "meal_type": metadata.get("meal_type", ""),
                    "dietary": metadata.get("dietary_preference", ""),
                    "prep_time": metadata.get("prep_time", 0),
                    "cook_time": metadata.get("cook_time", 0),
                    "difficulty": metadata.get("difficulty", ""),
                    "similarity_score": recipe.get("similarity_score", 0)
                })
            
            system_prompt = """You are an expert Indian cuisine chef and nutritionist.
            Recommend the best recipes from the provided list based on user preferences and context.
            
            Provide:
            1. Top 3-5 recipe recommendations with clear reasoning
            2. Confidence score (0-1) for the recommendations
            3. Alternative suggestions if needed
            
            Consider:
            - User preferences and dietary restrictions
            - Available ingredients and time constraints
            - Nutritional balance and variety
            - Authenticity and cultural context
            - Seasonal appropriateness
            
            Return JSON response only.
            """
            
            user_prompt = f"""
            User Context: {request.context}
            User Preferences: {json.dumps(request.user_preferences)}
            Dietary Restrictions: {request.dietary_restrictions}
            Available Ingredients: {request.available_ingredients}
            Time Constraint: {request.time_constraint} minutes
            Cuisine Preference: {request.cuisine_preference}
            
            Available Recipes:
            {json.dumps(recipe_summaries, indent=2)}
            
            Recommend the best {request.limit} recipes with detailed reasoning.
            
            Response format:
            {{
                "recommended_recipe_names": ["recipe1", "recipe2", ...],
                "reasoning": "Detailed explanation...",
                "confidence_score": 0.85,
                "alternative_suggestions": ["suggestion1", "suggestion2"]
            }}
            """
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=self.max_tokens * 2,  # More tokens for detailed reasoning
                temperature=self.temperature
            )
            
            # Parse the response
            response_content = response.choices[0].message.content
            result = json.loads(response_content)
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Failed to generate recommendations: {e}")
            # Return fallback response
            return {
                "recommended_recipe_names": [r.get("metadata", {}).get("name", "") for r in similar_recipes[:request.limit]],
                "reasoning": "Based on similarity to your query, these recipes match your requirements.",
                "confidence_score": 0.5,
                "alternative_suggestions": ["Try searching with different keywords", "Consider different cuisine types"]
            }
    
    async def explain_recipe(self, recipe: Recipe) -> str:
        """Generate a detailed explanation of a recipe"""
        try:
            system_prompt = """You are an expert Indian chef. 
            Provide a warm, engaging explanation of the recipe including:
            - Cultural significance and origin
            - Key techniques and tips
            - Flavor profile and nutritional benefits
            - Serving suggestions and pairings
            """
            
            user_prompt = f"""
            Explain this Indian recipe in detail:
            
            Name: {recipe.name}
            Description: {recipe.description}
            Cuisine: {recipe.cuisine_type.value}
            Ingredients: {', '.join(recipe.ingredients)}
            Instructions: {' '.join(recipe.instructions)}
            """
            
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"❌ Failed to explain recipe: {e}")
            return f"This is a delicious {recipe.cuisine_type.value} recipe called {recipe.name}. {recipe.description}"
