"""
Main RAG service that orchestrates all components
"""

from typing import List, Dict, Any, Optional
import logging
import time

from ..models import (
    Recipe, RecipeSearchRequest, RecipeRecommendationRequest,
    RecipeSearchResponse, RecipeRecommendationResponse
)
from .database_service import DatabaseService
from .embedding_service import EmbeddingService
from .llm_service import LLMService

logger = logging.getLogger(__name__)


class RAGService:
    """Main service that orchestrates the RAG pipeline"""
    
    def __init__(self):
        self.db_service = DatabaseService()
        self.embedding_service = EmbeddingService()
        self.llm_service = LLMService()
    
    async def initialize(self):
        """Initialize all services"""
        try:
            logger.info("🔄 Initializing RAG service...")
            
            await self.embedding_service.initialize()
            await self.db_service.initialize()
            await self.llm_service.initialize()
            
            logger.info("✅ RAG service initialized successfully")
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize RAG service: {e}")
            raise
    
    async def search_recipes(self, request: RecipeSearchRequest) -> RecipeSearchResponse:
        """Search for recipes using the RAG pipeline"""
        start_time = time.time()
        
        try:
            logger.info(f"🔍 Searching recipes with query: {request.query}")
            
            # Step 1: Transform query using LLM
            query_transformation = await self.llm_service.transform_query(request.query)
            enhanced_query = query_transformation.transformed_query
            
            logger.info(f"📝 Enhanced query: {enhanced_query}")
            
            # Step 2: Generate embedding for the enhanced query
            query_embedding = self.embedding_service.generate_embedding(enhanced_query)
            
            # Step 3: Prepare filters based on request
            filters = self._prepare_filters(request, query_transformation.extracted_entities)
            
            # Step 4: Search in vector database
            similar_recipes = await self.db_service.search_similar_recipes(
                query_embedding=query_embedding,
                limit=request.limit,
                filters=filters
            )
            
            # Step 5: Convert results to Recipe objects
            recipes = await self._format_search_results(similar_recipes)
            
            search_time = time.time() - start_time
            
            logger.info(f"✅ Found {len(recipes)} recipes in {search_time:.2f} seconds")
            
            return RecipeSearchResponse(
                recipes=recipes,
                total_count=len(recipes),
                query_used=enhanced_query,
                search_time=search_time
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to search recipes: {e}")
            raise
    
    async def get_recommendations(self, request: RecipeRecommendationRequest) -> RecipeRecommendationResponse:
        """Get personalized recipe recommendations"""
        try:
            logger.info(f"🎯 Generating recommendations for context: {request.context}")
            
            # Step 1: Transform context to search query
            query_transformation = await self.llm_service.transform_query(request.context)
            enhanced_query = query_transformation.transformed_query
            
            # Step 2: Generate embedding for the context
            context_embedding = self.embedding_service.generate_embedding(enhanced_query)
            
            # Step 3: Prepare filters based on preferences
            filters = self._prepare_recommendation_filters(request)
            
            # Step 4: Get similar recipes
            similar_recipes = await self.db_service.search_similar_recipes(
                query_embedding=context_embedding,
                limit=request.limit * 3,  # Get more options for LLM to choose from
                filters=filters
            )
            
            # Step 5: Use LLM to generate personalized recommendations
            llm_response = await self.llm_service.generate_recommendations(request, similar_recipes)
            
            # Step 6: Filter and format final recommendations
            recommended_names = llm_response.get("recommended_recipe_names", [])
            final_recipes = []
            
            for recipe_data in similar_recipes:
                recipe_name = recipe_data.get("metadata", {}).get("name", "")
                if recipe_name in recommended_names:
                    recipe = await self._format_single_result(recipe_data)
                    if recipe:
                        final_recipes.append(recipe)
                
                if len(final_recipes) >= request.limit:
                    break
            
            logger.info(f"✅ Generated {len(final_recipes)} recommendations")
            
            return RecipeRecommendationResponse(
                recommendations=final_recipes,
                reasoning=llm_response.get("reasoning", ""),
                confidence_score=llm_response.get("confidence_score", 0.5),
                alternative_suggestions=llm_response.get("alternative_suggestions", [])
            )
            
        except Exception as e:
            logger.error(f"❌ Failed to generate recommendations: {e}")
            raise
    
    async def get_recipe_by_id(self, recipe_id: str) -> Optional[Recipe]:
        """Get a specific recipe by ID"""
        try:
            recipe_data = await self.db_service.get_recipe_by_id(recipe_id)
            if recipe_data:
                return await self._format_single_result(recipe_data)
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to get recipe {recipe_id}: {e}")
            raise
    
    async def add_recipe(self, recipe: Recipe):
        """Add a new recipe to the database"""
        try:
            # Generate embedding for the recipe
            recipe_text = self._recipe_to_search_text(recipe)
            embedding = self.embedding_service.generate_embedding(recipe_text)
            
            # Add to database
            await self.db_service.add_recipe(recipe, embedding)
            
            logger.info(f"✅ Added recipe: {recipe.name}")
            
        except Exception as e:
            logger.error(f"❌ Failed to add recipe: {e}")
            raise
    
    async def add_recipes_batch(self, recipes: List[Recipe]):
        """Add multiple recipes in batch"""
        try:
            # Generate embeddings for all recipes
            recipe_texts = [self._recipe_to_search_text(recipe) for recipe in recipes]
            embeddings = self.embedding_service.generate_embeddings_batch(recipe_texts)
            
            # Add to database
            await self.db_service.add_recipes_batch(recipes, embeddings)
            
            logger.info(f"✅ Added {len(recipes)} recipes in batch")
            
        except Exception as e:
            logger.error(f"❌ Failed to add recipe batch: {e}")
            raise
    
    def _prepare_filters(self, request: RecipeSearchRequest, extracted_entities: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare filters for database search"""
        filters = {}
        
        # Direct filters from request
        if request.cuisine_type:
            filters["cuisine_type"] = request.cuisine_type.value
        if request.meal_type:
            filters["meal_type"] = request.meal_type.value
        if request.dietary_preference:
            filters["dietary_preference"] = request.dietary_preference.value
        if request.difficulty:
            filters["difficulty"] = request.difficulty
        
        # Filters from extracted entities
        entities = extracted_entities
        if "cuisine_types" in entities and entities["cuisine_types"]:
            if not request.cuisine_type:  # Only if not already specified
                filters["cuisine_type"] = entities["cuisine_types"][0]
        
        if "dietary_preferences" in entities and entities["dietary_preferences"]:
            if not request.dietary_preference:
                filters["dietary_preference"] = entities["dietary_preferences"][0]
        
        return filters
    
    def _prepare_recommendation_filters(self, request: RecipeRecommendationRequest) -> Dict[str, Any]:
        """Prepare filters for recommendation search"""
        filters = {}
        
        if request.cuisine_preference:
            filters["cuisine_type"] = request.cuisine_preference.value
        
        if request.time_constraint:
            # This would need to be handled differently as ChromaDB doesn't support range queries easily
            # For now, we'll handle this in post-processing
            pass
        
        return filters
    
    async def _format_search_results(self, search_results: List[Dict[str, Any]]) -> List[Recipe]:
        """Format search results into Recipe objects"""
        recipes = []
        for result in search_results:
            recipe = await self._format_single_result(result)
            if recipe:
                recipes.append(recipe)
        return recipes
    
    async def _format_single_result(self, result: Dict[str, Any]) -> Optional[Recipe]:
        """Format a single search result into a Recipe object"""
        try:
            metadata = result.get("metadata", {})
            
            # This is a simplified conversion - in a real app, you'd store full recipe data
            # For now, we'll create a basic recipe from metadata
            recipe = Recipe(
                id=result.get("id", ""),
                name=metadata.get("name", ""),
                description="Recipe description",  # Would be stored in metadata
                cuisine_type=metadata.get("cuisine_type", "north_indian"),
                meal_type=metadata.get("meal_type", "lunch"),
                dietary_preference=metadata.get("dietary_preference", "vegetarian"),
                ingredients=[],  # Would be stored in metadata
                instructions=[],  # Would be stored in metadata
                prep_time=metadata.get("prep_time", 30),
                cook_time=metadata.get("cook_time", 30),
                servings=4,  # Default
                difficulty=metadata.get("difficulty", "Medium"),
                tags=[]  # Would be parsed from metadata
            )
            
            return recipe
            
        except Exception as e:
            logger.error(f"❌ Failed to format result: {e}")
            return None
    
    def _recipe_to_search_text(self, recipe: Recipe) -> str:
        """Convert recipe to searchable text for embedding generation"""
        ingredients_text = ", ".join(recipe.ingredients)
        instructions_text = " ".join(recipe.instructions)
        tags_text = ", ".join(recipe.tags)
        
        return f"""
        {recipe.name} - {recipe.description}
        {recipe.cuisine_type.value} {recipe.meal_type.value} recipe
        {recipe.dietary_preference.value}
        Ingredients: {ingredients_text}
        Instructions: {instructions_text}
        {recipe.difficulty} difficulty
        Tags: {tags_text}
        """.strip()
    
    async def get_service_status(self) -> Dict[str, Any]:
        """Get status of all services"""
        try:
            db_stats = await self.db_service.get_collection_stats()
            embedding_info = self.embedding_service.get_model_info()
            
            return {
                "database": db_stats,
                "embeddings": embedding_info,
                "llm_model": self.llm_service.model_name,
                "status": "healthy"
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get service status: {e}")
            return {"status": "error", "message": str(e)}
