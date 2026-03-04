"""
Utility functions for the Indian Recipe RAG application
"""

import re
import json
from typing import List, Dict, Any, Optional
import unicodedata
import logging

logger = logging.getLogger(__name__)


def clean_text(text: str) -> str:
    """Clean and normalize text"""
    if not text:
        return ""
    
    # Normalize unicode
    text = unicodedata.normalize('NFKD', text)
    
    # Remove extra whitespace
    text = re.sub(r'\s+', ' ', text)
    
    # Strip leading/trailing whitespace
    text = text.strip()
    
    return text


def extract_ingredients_from_text(text: str) -> List[str]:
    """Extract ingredients from recipe text using simple patterns"""
    # Common Indian ingredients
    common_ingredients = {
        'turmeric', 'cumin', 'coriander', 'garam masala', 'cardamom', 'cinnamon',
        'cloves', 'bay leaves', 'mustard seeds', 'fenugreek', 'asafoetida',
        'ginger', 'garlic', 'onion', 'tomato', 'green chilies', 'red chilies',
        'coconut', 'curry leaves', 'mint', 'cilantro', 'tamarind', 'jaggery',
        'ghee', 'oil', 'salt', 'sugar', 'rice', 'wheat flour', 'lentils',
        'chickpeas', 'paneer', 'yogurt', 'milk', 'cream'
    }
    
    found_ingredients = []
    text_lower = text.lower()
    
    for ingredient in common_ingredients:
        if ingredient in text_lower:
            found_ingredients.append(ingredient)
    
    return found_ingredients


def parse_cooking_time(text: str) -> int:
    """Parse cooking time from text and return minutes"""
    # Look for patterns like "30 minutes", "1 hour", "2 hrs"
    time_patterns = [
        r'(\d+)\s*(?:minutes?|mins?)',
        r'(\d+)\s*(?:hours?|hrs?)',
        r'(\d+):\d+',  # Time format like 1:30
    ]
    
    total_minutes = 0
    
    for pattern in time_patterns:
        matches = re.findall(pattern, text.lower())
        for match in matches:
            if 'hour' in pattern or 'hr' in pattern:
                total_minutes += int(match) * 60
            else:
                total_minutes += int(match)
    
    return total_minutes if total_minutes > 0 else 30  # Default 30 minutes


def categorize_cuisine_type(recipe_name: str, ingredients: List[str], description: str = "") -> str:
    """Categorize cuisine type based on recipe characteristics"""
    text = f"{recipe_name} {description} {' '.join(ingredients)}".lower()
    
    # Cuisine markers
    cuisine_markers = {
        'south_indian': ['dosa', 'idli', 'sambar', 'rasam', 'coconut', 'curry leaves', 'tamarind'],
        'north_indian': ['naan', 'roti', 'dal', 'paneer', 'cream', 'tomato gravy'],
        'gujarati': ['dhokla', 'khandvi', 'thepla', 'jaggery', 'sweet'],
        'punjabi': ['butter', 'cream', 'tandoor', 'kulcha', 'lassi'],
        'bengali': ['fish', 'mustard', 'poppy seeds', 'sweet', 'rasgulla'],
        'maharashtrian': ['vada pav', 'bhel', 'misal', 'kokum'],
        'rajasthani': ['dal baati', 'ker sangri', 'bajra', 'desert'],
        'kerala': ['appam', 'stew', 'fish curry', 'coconut oil'],
        'tamil': ['chettinad', 'pongal', 'kootu', 'mor kuzhambu'],
        'andhra': ['biryani', 'pickle', 'spicy', 'telugu'],    }
    
    scores = {}
    for cuisine, markers in cuisine_markers.items():
        score = sum(1 for marker in markers if marker in text)
        if score > 0:
            scores[cuisine] = score
    
    if scores:
        return max(scores.keys(), key=scores.get)
    
    return 'north_indian'  # Default


def determine_meal_type(recipe_name: str, description: str = "") -> str:
    """Determine meal type based on recipe characteristics"""
    text = f"{recipe_name} {description}".lower()
    
    meal_markers = {
        'breakfast': ['breakfast', 'morning', 'paratha', 'poha', 'upma', 'idli', 'dosa'],
        'lunch': ['lunch', 'rice', 'dal', 'curry', 'sabzi', 'thali'],
        'dinner': ['dinner', 'biryani', 'pulao', 'heavy', 'main course'],
        'snack': ['snack', 'chaat', 'samosa', 'pakora', 'bhel', 'namkeen'],
        'dessert': ['dessert', 'sweet', 'halwa', 'kheer', 'laddu', 'barfi', 'rasgulla'],
        'beverage': ['tea', 'chai', 'lassi', 'juice', 'drink', 'beverage']
    }
    
    for meal_type, markers in meal_markers.items():
        if any(marker in text for marker in markers):
            return meal_type
    
    return 'lunch'  # Default


def determine_dietary_preference(ingredients: List[str], description: str = "") -> str:
    """Determine dietary preference based on ingredients"""
    ingredients_text = ' '.join(ingredients).lower()
    description_text = description.lower()
    combined_text = f"{ingredients_text} {description_text}"
    
    # Non-vegetarian markers
    non_veg_markers = ['chicken', 'mutton', 'lamb', 'fish', 'prawns', 'meat', 'beef', 'pork', 'egg']
    if any(marker in combined_text for marker in non_veg_markers):
        return 'non_vegetarian'
    
    # Vegan markers (no dairy)
    dairy_markers = ['milk', 'yogurt', 'paneer', 'butter', 'ghee', 'cream', 'cheese']
    has_dairy = any(marker in combined_text for marker in dairy_markers)
    
    if not has_dairy and 'vegan' in combined_text:
        return 'vegan'
    
    # Jain markers (no root vegetables)
    root_vegetables = ['onion', 'garlic', 'potato', 'carrot', 'radish', 'ginger']
    has_root_vegetables = any(marker in combined_text for marker in root_vegetables)
    
    if not has_root_vegetables and ('jain' in combined_text or 'no onion' in combined_text):
        return 'jain'
    
    return 'vegetarian'  # Default for Indian cuisine


def determine_difficulty(instructions: List[str], prep_time: int, cook_time: int) -> str:
    """Determine recipe difficulty based on various factors"""
    total_time = prep_time + cook_time
    instruction_count = len(instructions)
    
    # Calculate complexity score
    complexity_score = 0
    
    # Time factor
    if total_time > 120:  # More than 2 hours
        complexity_score += 2
    elif total_time > 60:  # More than 1 hour
        complexity_score += 1
    
    # Instruction count factor
    if instruction_count > 10:
        complexity_score += 2
    elif instruction_count > 5:
        complexity_score += 1
    
    # Check for complex techniques
    complex_techniques = ['marinate', 'ferment', 'slow cook', 'pressure cook', 'deep fry', 'tempering']
    instructions_text = ' '.join(instructions).lower()
    
    for technique in complex_techniques:
        if technique in instructions_text:
            complexity_score += 1
    
    # Determine difficulty
    if complexity_score >= 4:
        return 'Hard'
    elif complexity_score >= 2:
        return 'Medium'
    else:
        return 'Easy'


def generate_recipe_tags(recipe_name: str, ingredients: List[str], cuisine_type: str, meal_type: str) -> List[str]:
    """Generate relevant tags for a recipe"""
    tags = []
    
    # Add cuisine type
    tags.append(cuisine_type.replace('_', ' ').title())
    
    # Add meal type
    tags.append(meal_type.title())
    
    # Add cooking method tags
    ingredients_text = ' '.join(ingredients).lower()
    recipe_text = recipe_name.lower()
    
    if any(term in recipe_text for term in ['fried', 'fry']):
        tags.append('Fried')
    if any(term in recipe_text for term in ['curry', 'gravy']):
        tags.append('Curry')
    if any(term in recipe_text for term in ['roasted', 'roast']):
        tags.append('Roasted')
    if any(term in recipe_text for term in ['steamed', 'steam']):
        tags.append('Steamed')
    if 'spicy' in recipe_text or 'hot' in recipe_text:
        tags.append('Spicy')
    if 'sweet' in recipe_text:
        tags.append('Sweet')
    
    # Add ingredient-based tags
    if 'rice' in ingredients_text:
        tags.append('Rice Based')
    if any(dal in ingredients_text for dal in ['dal', 'lentil', 'chickpea']):
        tags.append('Protein Rich')
    if 'coconut' in ingredients_text:
        tags.append('Coconut')
    if any(veg in ingredients_text for veg in ['spinach', 'vegetables', 'greens']):
        tags.append('Healthy')
    
    return list(set(tags))  # Remove duplicates


def validate_recipe_data(recipe_dict: Dict[str, Any]) -> Dict[str, List[str]]:
    """Validate recipe data and return validation errors"""
    errors = {}
    
    required_fields = ['name', 'ingredients', 'instructions', 'prep_time', 'cook_time']
    
    for field in required_fields:
        if field not in recipe_dict or not recipe_dict[field]:
            if 'required_fields' not in errors:
                errors['required_fields'] = []
            errors['required_fields'].append(f"Missing required field: {field}")
    
    # Validate data types
    if 'prep_time' in recipe_dict and not isinstance(recipe_dict['prep_time'], int):
        if 'data_types' not in errors:
            errors['data_types'] = []
        errors['data_types'].append("prep_time must be an integer")
    
    if 'cook_time' in recipe_dict and not isinstance(recipe_dict['cook_time'], int):
        if 'data_types' not in errors:
            errors['data_types'] = []
        errors['data_types'].append("cook_time must be an integer")
    
    if 'ingredients' in recipe_dict and not isinstance(recipe_dict['ingredients'], list):
        if 'data_types' not in errors:
            errors['data_types'] = []
        errors['data_types'].append("ingredients must be a list")
    
    if 'instructions' in recipe_dict and not isinstance(recipe_dict['instructions'], list):
        if 'data_types' not in errors:
            errors['data_types'] = []
        errors['data_types'].append("instructions must be a list")
    
    return errors


def format_recipe_for_display(recipe: Dict[str, Any]) -> str:
    """Format recipe for display purposes"""
    formatted = f"**{recipe.get('name', 'Unknown Recipe')}**\n\n"
    
    if recipe.get('description'):
        formatted += f"*{recipe['description']}*\n\n"
    
    # Recipe info
    formatted += "**Recipe Info:**\n"
    formatted += f"- Cuisine: {recipe.get('cuisine_type', 'Unknown').replace('_', ' ').title()}\n"
    formatted += f"- Meal Type: {recipe.get('meal_type', 'Unknown').title()}\n"
    formatted += f"- Dietary: {recipe.get('dietary_preference', 'Unknown').replace('_', ' ').title()}\n"
    formatted += f"- Prep Time: {recipe.get('prep_time', 0)} minutes\n"
    formatted += f"- Cook Time: {recipe.get('cook_time', 0)} minutes\n"
    formatted += f"- Servings: {recipe.get('servings', 'Unknown')}\n"
    formatted += f"- Difficulty: {recipe.get('difficulty', 'Unknown')}\n\n"
    
    # Ingredients
    if recipe.get('ingredients'):
        formatted += "**Ingredients:**\n"
        for ingredient in recipe['ingredients']:
            formatted += f"- {ingredient}\n"
        formatted += "\n"
    
    # Instructions
    if recipe.get('instructions'):
        formatted += "**Instructions:**\n"
        for i, instruction in enumerate(recipe['instructions'], 1):
            formatted += f"{i}. {instruction}\n"
        formatted += "\n"
    
    # Tags
    if recipe.get('tags'):
        formatted += f"**Tags:** {', '.join(recipe['tags'])}\n"
    
    return formatted
