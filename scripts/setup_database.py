"""
Script to set up the database with sample Indian recipes
"""

import asyncio
import json
import uuid
import sys
import os
from pathlib import Path
import re
from typing import List, Dict, Any

# Add src to path
sys.path.append(str(Path(__file__).parent.parent))

from src.models import Recipe, CuisineType, MealType, DietaryPreference
from src.services.rag_service import RAGService
from src.utils.data_loader import RecipeDataLoader
from dotenv import load_dotenv

# Import datasets library
from datasets import load_dataset
import pandas as pd

# Load environment variables
load_dotenv()


def create_sample_recipes():
    """Load Indian recipes from dataset using RecipeDataLoader"""
    print("🔄 Loading recipes from dataset...")
    
    data_loader = RecipeDataLoader()
    recipes = []
    
    # Try multiple data sources in order of preference
    data_sources = [
        ("HuggingFace dataset", lambda: data_loader.load_from_huggingface_dataset("recipe_nlg")),
        ("Local CSV file", lambda: data_loader.load_from_csv("data/indian_recipes.csv")),
        ("Local JSON file", lambda: data_loader.load_from_json("data/indian_recipes.json")),
        ("Sample dataset", lambda: data_loader.create_sample_indian_dataset())
    ]
    
    for source_name, load_func in data_sources:
        try:
            print(f"📥 Trying to load from {source_name}...")
            recipes = load_func()
            
            if recipes and len(recipes) > 0:
                print(f"✅ Successfully loaded {len(recipes)} recipes from {source_name}")
                break
            else:
                print(f"⚠️ No recipes found in {source_name}")
                
        except Exception as e:
            print(f"❌ Failed to load from {source_name}: {e}")
            continue
    
    # If no sources worked, try to download sample data
    if not recipes:
        print("🔄 Attempting to download sample data...")
        if data_loader.download_sample_data():
            try:
                recipes = data_loader.load_from_csv("data/indian_recipes.csv")
                if recipes:
                    print(f"✅ Successfully loaded {len(recipes)} recipes from downloaded data")
            except Exception as e:
                print(f"❌ Failed to load downloaded data: {e}")
    
    # Final fallback to hardcoded recipes
    if not recipes:
        print("🔄 Using fallback sample recipes...")
        recipes = _create_fallback_recipes()
    
    # Limit the number of recipes for initial setup
    max_recipes = 100
    if len(recipes) > max_recipes:
        print(f"📊 Limiting to first {max_recipes} recipes for performance")
        recipes = recipes[:max_recipes]
    
    print(f"✅ Final dataset contains {len(recipes)} recipes")
    return recipes


def _parse_ingredients(ingredients_text: str) -> List[str]:
    """Parse ingredients from text"""
    if not ingredients_text:
        return []
    
    # Split by common delimiters and clean
    ingredients = []
    for line in ingredients_text.split('\n'):
        line = line.strip()
        if line and not line.startswith('#'):
            # Remove quantities and measurements
            clean_ingredient = re.sub(r'^\d+[\s\d\/]*\s*(cups?|tbsp|tsp|oz|lbs?|pounds?|grams?|kg|ml|l)?\s*', '', line, flags=re.IGNORECASE)
            clean_ingredient = re.sub(r'^\d+[\s\d\/]*\s*', '', clean_ingredient)
            clean_ingredient = clean_ingredient.strip()
            if clean_ingredient:
                ingredients.append(clean_ingredient)
    
    return ingredients[:15]  # Limit to 15 ingredients


def _parse_instructions(instructions_text: str) -> List[str]:
    """Parse instructions from text"""
    if not instructions_text:
        return []
    
    instructions = []
    for line in instructions_text.split('\n'):
        line = line.strip()
        if line and not line.startswith('#'):
            # Remove step numbers
            clean_instruction = re.sub(r'^\d+\.\s*', '', line)
            clean_instruction = clean_instruction.strip()
            if clean_instruction:
                instructions.append(clean_instruction)
    
    return instructions[:10]  # Limit to 10 instructions


def _determine_cuisine_type(title: str, ingredients: str) -> CuisineType:
    """Determine cuisine type based on title and ingredients"""
    text = (title + ' ' + ingredients).lower()
    
    if any(word in text for word in ['south indian', 'dosa', 'idli', 'sambar', 'rasam']):
        return CuisineType.SOUTH_INDIAN
    elif any(word in text for word in ['gujarati', 'dhokla', 'thepla', 'khakhra']):
        return CuisineType.GUJARATI
    elif any(word in text for word in ['bengali', 'fish', 'machher', 'rossogolla']):
        return CuisineType.BENGALI
    elif any(word in text for word in ['punjabi', 'lassi', 'makki', 'sarson']):
        return CuisineType.PUNJABI
    elif any(word in text for word in ['rajasthani', 'dal baati', 'gatte']):
        return CuisineType.RAJASTHANI
    elif any(word in text for word in ['kerala', 'coconut', 'curry leaves', 'appam']):
        return CuisineType.KERALA
    elif any(word in text for word in ['tamil', 'chettinad', 'pongal']):
        return CuisineType.TAMIL
    elif any(word in text for word in ['andhra', 'biryani', 'spicy']):
        return CuisineType.ANDHRA
    elif any(word in text for word in ['kashmiri', 'wazwan', 'kahwa']):
        return CuisineType.KASHMIRI
    elif any(word in text for word in ['coastal', 'fish curry', 'prawn']):
        return CuisineType.COASTAL
    elif any(word in text for word in ['maharashtrian', 'vada pav', 'misal']):
        return CuisineType.MAHARASHTRIAN
    else:
        return CuisineType.NORTH_INDIAN  # Default


def _determine_meal_type(title: str) -> MealType:
    """Determine meal type based on title"""
    title_lower = title.lower()
    
    if any(word in title_lower for word in ['breakfast', 'morning', 'idli', 'dosa', 'upma', 'poha']):
        return MealType.BREAKFAST
    elif any(word in title_lower for word in ['dessert', 'sweet', 'gulab jamun', 'kheer', 'halwa', 'laddu']):
        return MealType.DESSERT
    elif any(word in title_lower for word in ['snack', 'samosa', 'pakora', 'vada', 'chaat']):
        return MealType.SNACK
    elif any(word in title_lower for word in ['tea', 'coffee', 'lassi', 'juice', 'drink']):
        return MealType.BEVERAGE
    elif any(word in title_lower for word in ['dinner', 'biryani', 'curry']):
        return MealType.DINNER
    else:
        return MealType.LUNCH  # Default


def _determine_dietary_preference(ingredients: str) -> DietaryPreference:
    """Determine dietary preference based on ingredients"""
    ingredients_lower = ingredients.lower()
    
    if any(word in ingredients_lower for word in ['chicken', 'mutton', 'lamb', 'beef', 'fish', 'prawn', 'meat']):
        return DietaryPreference.NON_VEGETARIAN
    elif any(word in ingredients_lower for word in ['no onion', 'no garlic', 'jain']):
        return DietaryPreference.JAIN
    elif any(word in ingredients_lower for word in ['vegan', 'no dairy', 'no milk', 'no ghee']):
        return DietaryPreference.VEGAN
    else:
        return DietaryPreference.VEGETARIAN  # Default


def _extract_cooking_times(instructions: str) -> tuple:
    """Extract prep and cook times from instructions"""
    prep_time = 30  # Default
    cook_time = 30  # Default
    
    # Look for time mentions in instructions
    time_pattern = r'(\d+)\s*(minutes?|mins?|hours?|hrs?)'
    times = re.findall(time_pattern, instructions.lower())
    
    if times:
        total_time = sum(int(time[0]) * (60 if 'hour' in time[1] or 'hr' in time[1] else 1) for time in times)
        prep_time = min(total_time // 2, 60)
        cook_time = min(total_time - prep_time, 90)
    
    return prep_time, cook_time


def _determine_difficulty(instructions: List[str], total_time: int) -> str:
    """Determine difficulty based on instructions and time"""
    if len(instructions) <= 3 and total_time <= 30:
        return "Easy"
    elif len(instructions) <= 6 and total_time <= 60:
        return "Medium"
    else:
        return "Hard"


def _estimate_servings(ingredients: str) -> int:
    """Estimate number of servings"""
    # Look for serving mentions or estimate based on ingredient quantities
    serving_pattern = r'serves?\s*(\d+)|(\d+)\s*servings?'
    match = re.search(serving_pattern, ingredients.lower())
    
    if match:
        return int(match.group(1) or match.group(2))
    
    return 4  # Default


def _generate_description(title: str, cuisine_type: CuisineType) -> str:
    """Generate a description based on title and cuisine"""
    return f"Delicious {cuisine_type.value.replace('_', ' ').title()} recipe for {title}"


def _generate_tags(title: str, ingredients: str) -> List[str]:
    """Generate tags based on title and ingredients"""
    tags = []
    text = (title + ' ' + ingredients).lower()
    
    # Cuisine tags
    if 'spicy' in text:
        tags.append('Spicy')
    if 'sweet' in text:
        tags.append('Sweet')
    if 'healthy' in text:
        tags.append('Healthy')
    if any(word in text for word in ['rice', 'biryani']):
        tags.append('Rice')
    if any(word in text for word in ['curry', 'gravy']):
        tags.append('Curry')
    if 'coconut' in text:
        tags.append('Coconut')
    if any(word in text for word in ['festival', 'celebration']):
        tags.append('Festive')
    
    return tags


def _create_fallback_recipes() -> List[Recipe]:
    """Create a few fallback recipes if dataset loading fails"""
    return [
        Recipe(
            id=str(uuid.uuid4()),
            name="Butter Chicken",
            description="Creamy and flavorful North Indian curry with tender chicken",
            cuisine_type=CuisineType.NORTH_INDIAN,
            meal_type=MealType.DINNER,
            dietary_preference=DietaryPreference.NON_VEGETARIAN,
            ingredients=["chicken", "butter", "tomatoes", "cream", "spices"],
            instructions=["Marinate chicken", "Cook in creamy tomato sauce", "Serve hot"],
            prep_time=30,
            cook_time=45,
            servings=4,
            difficulty="Medium",
            tags=["North Indian", "Curry", "Popular"]
        ),
        Recipe(
            id=str(uuid.uuid4()),
            name="Dal Tadka",
            description="Simple and nutritious lentil curry with tempering",
            cuisine_type=CuisineType.NORTH_INDIAN,
            meal_type=MealType.LUNCH,
            dietary_preference=DietaryPreference.VEGETARIAN,
            ingredients=["lentils", "onion", "tomato", "spices", "ghee"],
            instructions=["Cook lentils", "Prepare tempering", "Mix and simmer"],
            prep_time=15,
            cook_time=30,
            servings=4,
            difficulty="Easy",
            tags=["Vegetarian", "Healthy", "Protein"]
        )
    ]


async def setup_database():
    """Set up the database with sample recipes"""
    print("🔄 Setting up database with sample recipes...")
    
    try:
        # Initialize RAG service
        # rag_service = RAGService()
        # await rag_service.initialize()
        
        # Create sample recipes
        recipes = create_sample_recipes()
        
        print(f"📝 Created {len(recipes)} sample recipes")
        
        # Add recipes to database in batch
        # await rag_service.add_recipes_batch(recipes)
        
        print("✅ Database setup completed successfully!")
        
        # Get status
        # status = await rag_service.get_service_status()
        print(f"📊 Database contains {status['database']['total_recipes']} recipes")
        
    except Exception as e:
        print(f"❌ Database setup failed: {e}")
        raise


if __name__ == "__main__":
    print("🍛 Setting up Indian Recipe RAG Database...")
    asyncio.run(setup_database())
