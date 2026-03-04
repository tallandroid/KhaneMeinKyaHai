"""
Data loading utilities for Indian recipes
"""

import json
import csv
import uuid
from typing import List, Dict, Any, Optional
from pathlib import Path
import requests
import pandas as pd

from ..models import Recipe, CuisineType, MealType, DietaryPreference


class RecipeDataLoader:
    """Utility class for loading recipe data from various sources"""
    
    def __init__(self):
        self.data_dir = Path(__file__).parent.parent.parent / "data"
        self.data_dir.mkdir(exist_ok=True)
    
    def load_from_huggingface_dataset(self, dataset_name: str = "recipe_nlg") -> List[Recipe]:
        """Load recipes from HuggingFace dataset"""
        try:
            from datasets import load_dataset
            
            print(f"📥 Loading from HuggingFace dataset: {dataset_name}")
            dataset = load_dataset(dataset_name, split="train")
            df = pd.DataFrame(dataset)
            
            # Filter for Indian recipes
            indian_recipes = self._filter_indian_recipes(df)
            recipes = self._convert_to_recipes(indian_recipes)
            
            print(f"✅ Loaded {len(recipes)} recipes from {dataset_name}")
            return recipes
            
        except Exception as e:
            print(f"❌ Failed to load from HuggingFace dataset: {e}")
            return []
    
    def load_from_csv(self, csv_path: str) -> List[Recipe]:
        """Load recipes from CSV file"""
        try:
            print(f"📥 Loading from CSV: {csv_path}")
            df = pd.read_csv(csv_path)
            recipes = self._convert_to_recipes(df)
            
            print(f"✅ Loaded {len(recipes)} recipes from CSV")
            return recipes
            
        except Exception as e:
            print(f"❌ Failed to load from CSV: {e}")
            return []
    
    def load_from_json(self, json_path: str) -> List[Recipe]:
        """Load recipes from JSON file"""
        try:
            print(f"📥 Loading from JSON: {json_path}")
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            recipes = []
            for item in data:
                recipe = self._convert_dict_to_recipe(item)
                if recipe:
                    recipes.append(recipe)
            
            print(f"✅ Loaded {len(recipes)} recipes from JSON")
            return recipes
            
        except Exception as e:
            print(f"❌ Failed to load from JSON: {e}")
            return []
    
    def download_sample_data(self) -> bool:
        """Download sample Indian recipes data"""
        try:
            # Download from a sample source (this is a placeholder URL)
            sample_data_url = "https://raw.githubusercontent.com/sameeragunarathne/indian-food-dataset/main/indian_food.csv"
            
            response = requests.get(sample_data_url, timeout=30)
            if response.status_code == 200:
                csv_path = self.data_dir / "indian_recipes.csv"
                with open(csv_path, 'w', encoding='utf-8') as f:
                    f.write(response.text)
                
                print(f"✅ Downloaded sample data to {csv_path}")
                return True
            else:
                print(f"❌ Failed to download sample data: HTTP {response.status_code}")
                return False
                
        except Exception as e:
            print(f"❌ Failed to download sample data: {e}")
            return False
    
    def create_sample_indian_dataset(self) -> List[Recipe]:
        """Create a comprehensive sample Indian dataset"""
        sample_recipes_data = [
            {
                "name": "Butter Chicken",
                "description": "Creamy tomato-based curry with tender chicken pieces",
                "cuisine": "north_indian",
                "meal_type": "dinner",
                "dietary": "non_vegetarian",
                "ingredients": ["chicken breast", "butter", "tomatoes", "heavy cream", "onions", "garlic", "ginger", "garam masala", "cumin", "red chili powder"],
                "instructions": ["Marinate chicken with yogurt and spices", "Cook chicken until golden", "Prepare tomato-onion base", "Add cream and butter", "Simmer and serve"],
                "prep_time": 30,
                "cook_time": 45,
                "difficulty": "medium",
                "tags": ["popular", "creamy", "north indian"]
            },
            {
                "name": "Masala Dosa",
                "description": "Crispy fermented crepe with spiced potato filling",
                "cuisine": "south_indian",
                "meal_type": "breakfast",
                "dietary": "vegetarian",
                "ingredients": ["dosa batter", "potatoes", "onions", "mustard seeds", "curry leaves", "turmeric", "green chilies"],
                "instructions": ["Prepare fermented batter", "Make potato filling", "Spread batter on griddle", "Add filling and fold"],
                "prep_time": 20,
                "cook_time": 15,
                "difficulty": "medium",
                "tags": ["fermented", "healthy", "traditional"]
            },
            {
                "name": "Palak Paneer",
                "description": "Spinach curry with cottage cheese cubes",
                "cuisine": "north_indian",
                "meal_type": "lunch",
                "dietary": "vegetarian",
                "ingredients": ["spinach", "paneer", "onions", "tomatoes", "ginger", "garlic", "cumin", "garam masala"],
                "instructions": ["Blanch spinach", "Prepare base gravy", "Add spinach puree", "Add paneer cubes"],
                "prep_time": 20,
                "cook_time": 25,
                "difficulty": "easy",
                "tags": ["healthy", "green", "protein rich"]
            },
            # Add more sample recipes...
        ]
        
        recipes = []
        for data in sample_recipes_data:
            recipe = self._convert_dict_to_recipe(data)
            if recipe:
                recipes.append(recipe)
        
        return recipes
    
    def _filter_indian_recipes(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter DataFrame for Indian recipes"""
        indian_keywords = [
            'curry', 'masala', 'biryani', 'dal', 'paneer', 'tandoor', 'naan',
            'garam', 'turmeric', 'cumin', 'coriander', 'cardamom', 'indian',
            'coconut', 'tamarind', 'ghee', 'cilantro', 'mint'
        ]
        
        # Check title and ingredients columns
        title_col = 'title' if 'title' in df.columns else 'name'
        ingredients_col = 'ingredients' if 'ingredients' in df.columns else 'ingredients_list'
        
        if title_col in df.columns:
            title_mask = df[title_col].str.lower().str.contains('|'.join(indian_keywords), na=False)
        else:
            title_mask = pd.Series([False] * len(df))
        
        if ingredients_col in df.columns:
            ingredients_mask = df[ingredients_col].str.lower().str.contains('|'.join(indian_keywords), na=False)
        else:
            ingredients_mask = pd.Series([False] * len(df))
        
        return df[title_mask | ingredients_mask]
    
    def _convert_to_recipes(self, df: pd.DataFrame) -> List[Recipe]:
        """Convert DataFrame to Recipe objects"""
        recipes = []
        
        for idx, row in df.iterrows():
            try:
                recipe_dict = {
                    "name": row.get('title', row.get('name', f"Recipe {idx}")),
                    "description": row.get('description', "Traditional Indian recipe"),
                    "cuisine": self._determine_cuisine(row),
                    "meal_type": self._determine_meal_type(row),
                    "dietary": self._determine_dietary(row),
                    "ingredients": self._parse_ingredients(row),
                    "instructions": self._parse_instructions(row),
                    "prep_time": self._extract_time(row, 'prep'),
                    "cook_time": self._extract_time(row, 'cook'),
                    "difficulty": self._determine_difficulty(row),
                    "tags": self._generate_tags(row)
                }
                
                recipe = self._convert_dict_to_recipe(recipe_dict)
                if recipe:
                    recipes.append(recipe)
                    
            except Exception as e:
                print(f"⚠️ Skipping recipe {idx}: {e}")
                continue
        
        return recipes
    
    def _convert_dict_to_recipe(self, data: Dict[str, Any]) -> Optional[Recipe]:
        """Convert dictionary to Recipe object"""
        try:
            # Map cuisine strings to enums
            cuisine_map = {
                'north_indian': CuisineType.NORTH_INDIAN,
                'south_indian': CuisineType.SOUTH_INDIAN,
                'gujarati': CuisineType.GUJARATI,
                'bengali': CuisineType.BENGALI,
                'punjabi': CuisineType.PUNJABI,
                'maharashtrian': CuisineType.MAHARASHTRIAN,
                'rajasthani': CuisineType.RAJASTHANI,
                'kerala': CuisineType.KERALA,
                'tamil': CuisineType.TAMIL,
                'andhra': CuisineType.ANDHRA,
                'kashmiri': CuisineType.KASHMIRI,
                'coastal': CuisineType.COASTAL
            }
            
            meal_map = {
                'breakfast': MealType.BREAKFAST,
                'lunch': MealType.LUNCH,
                'dinner': MealType.DINNER,
                'snack': MealType.SNACK,
                'dessert': MealType.DESSERT,
                'beverage': MealType.BEVERAGE
            }
            
            dietary_map = {
                'vegetarian': DietaryPreference.VEGETARIAN,
                'non_vegetarian': DietaryPreference.NON_VEGETARIAN,
                'vegan': DietaryPreference.VEGAN,
                'jain': DietaryPreference.JAIN,
                'gluten_free': DietaryPreference.GLUTEN_FREE
            }
            
            return Recipe(
                id=str(uuid.uuid4()),
                name=data.get('name', 'Unknown Recipe'),
                description=data.get('description', 'Traditional Indian recipe'),
                cuisine_type=cuisine_map.get(data.get('cuisine', 'north_indian'), CuisineType.NORTH_INDIAN),
                meal_type=meal_map.get(data.get('meal_type', 'lunch'), MealType.LUNCH),
                dietary_preference=dietary_map.get(data.get('dietary', 'vegetarian'), DietaryPreference.VEGETARIAN),
                ingredients=data.get('ingredients', []),
                instructions=data.get('instructions', []),
                prep_time=data.get('prep_time', 30),
                cook_time=data.get('cook_time', 30),
                servings=data.get('servings', 4),
                difficulty=data.get('difficulty', 'Medium'),
                tags=data.get('tags', [])
            )
            
        except Exception as e:
            print(f"❌ Failed to convert dict to recipe: {e}")
            return None
    
    def _determine_cuisine(self, row: pd.Series) -> str:
        """Determine cuisine type from row data"""
        # Implementation similar to the functions in setup_database.py
        return "north_indian"  # Simplified for now
    
    def _determine_meal_type(self, row: pd.Series) -> str:
        """Determine meal type from row data"""
        return "lunch"  # Simplified for now
    
    def _determine_dietary(self, row: pd.Series) -> str:
        """Determine dietary preference from row data"""
        return "vegetarian"  # Simplified for now
    
    def _parse_ingredients(self, row: pd.Series) -> List[str]:
        """Parse ingredients from row data"""
        ingredients_col = 'ingredients' if 'ingredients' in row else 'ingredients_list'
        if ingredients_col in row and row[ingredients_col]:
            return str(row[ingredients_col]).split(',')[:10]
        return []
    
    def _parse_instructions(self, row: pd.Series) -> List[str]:
        """Parse instructions from row data"""
        instructions_col = 'instructions' if 'instructions' in row else 'directions'
        if instructions_col in row and row[instructions_col]:
            return str(row[instructions_col]).split('.')[:8]
        return []
    
    def _extract_time(self, row: pd.Series, time_type: str) -> int:
        """Extract cooking time from row data"""
        return 30  # Default
    
    def _determine_difficulty(self, row: pd.Series) -> str:
        """Determine difficulty from row data"""
        return "Medium"  # Default
    
    def _generate_tags(self, row: pd.Series) -> List[str]:
        """Generate tags from row data"""
        return []  # Simplified for now
