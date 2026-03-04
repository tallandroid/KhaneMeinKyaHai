"""
Database service using ChromaDB for vector storage and retrieval
"""

import chromadb
from chromadb.config import Settings
import os
from typing import List, Dict, Any, Optional
import json
import logging

from ..models import Recipe, EmbeddingDocument


logger = logging.getLogger(__name__)


class DatabaseService:
    """Service for managing ChromaDB vector database"""
    
    def __init__(self):
        self.client = None
        self.collection = None
        self.db_path = os.getenv("CHROMA_DB_PATH", "./data/chroma_db")
        self.collection_name = os.getenv("CHROMA_COLLECTION_NAME", "indian_recipes")
    
    async def initialize(self):
        """Initialize ChromaDB client and collection"""
        try:
            # Create ChromaDB client
            self.client = chromadb.PersistentClient(
                path=self.db_path,
                settings=Settings(
                    allow_reset=True,
                    anonymized_telemetry=False
                )
            )
            
            # Get or create collection
            self.collection = self.client.get_or_create_collection(
                name=self.collection_name,
                metadata={"description": "Indian recipes vector database"}
            )
            
            logger.info(f"✅ ChromaDB initialized with collection: {self.collection_name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize ChromaDB: {e}")
            raise
    
    async def add_recipe(self, recipe: Recipe, embedding: List[float]):
        """Add a single recipe to the database"""
        try:
            # Prepare document content
            content = self._recipe_to_text(recipe)
            
            # Prepare metadata
            metadata = {
                "recipe_id": recipe.id,
                "name": recipe.name,
                "cuisine_type": recipe.cuisine_type.value,
                "meal_type": recipe.meal_type.value,
                "dietary_preference": recipe.dietary_preference.value,
                "prep_time": recipe.prep_time,
                "cook_time": recipe.cook_time,
                "difficulty": recipe.difficulty,
                "ingredients_count": len(recipe.ingredients),
                "tags": json.dumps(recipe.tags)
            }
            
            # Add to collection
            self.collection.add(
                ids=[recipe.id],
                documents=[content],
                embeddings=[embedding],
                metadatas=[metadata]
            )
            
            logger.info(f"✅ Added recipe: {recipe.name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to add recipe {recipe.name}: {e}")
            raise
    
    async def add_recipes_batch(self, recipes: List[Recipe], embeddings: List[List[float]]):
        """Add multiple recipes in batch"""
        try:
            if len(recipes) != len(embeddings):
                raise ValueError("Number of recipes must match number of embeddings")
            
            ids = []
            documents = []
            metadatas = []
            
            for recipe in recipes:
                ids.append(recipe.id)
                documents.append(self._recipe_to_text(recipe))
                metadatas.append({
                    "recipe_id": recipe.id,
                    "name": recipe.name,
                    "cuisine_type": recipe.cuisine_type.value,
                    "meal_type": recipe.meal_type.value,
                    "dietary_preference": recipe.dietary_preference.value,
                    "prep_time": recipe.prep_time,
                    "cook_time": recipe.cook_time,
                    "difficulty": recipe.difficulty,
                    "ingredients_count": len(recipe.ingredients),
                    "tags": json.dumps(recipe.tags)
                })
            
            # Add batch to collection
            self.collection.add(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas
            )
            
            logger.info(f"✅ Added {len(recipes)} recipes in batch")
            
        except Exception as e:
            logger.error(f"❌ Failed to add recipe batch: {e}")
            raise
    
    async def search_similar_recipes(
        self,
        query_embedding: List[float],
        limit: int = 10,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for similar recipes using vector similarity"""
        try:
            # Prepare where clause for filtering
            where_clause = {}
            if filters:
                for key, value in filters.items():
                    if value is not None:
                        where_clause[key] = value
            
            # Perform similarity search
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=limit,
                where=where_clause if where_clause else None,
                include=["documents", "metadatas", "distances"]
            )
            
            # Format results
            formatted_results = []
            if results["ids"] and len(results["ids"]) > 0:
                for i, recipe_id in enumerate(results["ids"][0]):
                    formatted_results.append({
                        "id": recipe_id,
                        "content": results["documents"][0][i],
                        "metadata": results["metadatas"][0][i],
                        "similarity_score": 1 - results["distances"][0][i]  # Convert distance to similarity
                    })
            
            logger.info(f"✅ Found {len(formatted_results)} similar recipes")
            return formatted_results
            
        except Exception as e:
            logger.error(f"❌ Failed to search similar recipes: {e}")
            raise
    
    async def get_recipe_by_id(self, recipe_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific recipe by ID"""
        try:
            results = self.collection.get(
                ids=[recipe_id],
                include=["documents", "metadatas"]
            )
            
            if results["ids"] and len(results["ids"]) > 0:
                return {
                    "id": results["ids"][0],
                    "content": results["documents"][0],
                    "metadata": results["metadatas"][0]
                }
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to get recipe {recipe_id}: {e}")
            raise
    
    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about the collection"""
        try:
            count = self.collection.count()
            return {
                "total_recipes": count,
                "collection_name": self.collection_name,
                "db_path": self.db_path
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get collection stats: {e}")
            raise
    
    def _recipe_to_text(self, recipe: Recipe) -> str:
        """Convert recipe to searchable text"""
        ingredients_text = ", ".join(recipe.ingredients)
        instructions_text = " ".join(recipe.instructions)
        tags_text = ", ".join(recipe.tags)
        
        return f"""
        Recipe: {recipe.name}
        Description: {recipe.description}
        Cuisine: {recipe.cuisine_type.value}
        Meal Type: {recipe.meal_type.value}
        Dietary: {recipe.dietary_preference.value}
        Ingredients: {ingredients_text}
        Instructions: {instructions_text}
        Prep Time: {recipe.prep_time} minutes
        Cook Time: {recipe.cook_time} minutes
        Difficulty: {recipe.difficulty}
        Tags: {tags_text}
        """.strip()
    
    async def reset_database(self):
        """Reset the entire database (use with caution)"""
        try:
            self.client.reset()
            await self.initialize()
            logger.info("✅ Database reset successfully")
            
        except Exception as e:
            logger.error(f"❌ Failed to reset database: {e}")
            raise
