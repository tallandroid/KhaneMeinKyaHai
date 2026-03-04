<!-- Use this file to provide workspace-specific custom instructions to Copilot. For more details, visit https://code.visualstudio.com/docs/copilot/copilot-customization#_use-a-githubcopilotinstructionsmd-file -->

# Indian Recipe RAG Application - Copilot Instructions

## Project Overview
This is a Retrieval-Augmented Generation (RAG) application for recommending Indian recipes based on user preferences and dietary requirements. The application uses:

- **ChromaDB** for vector storage and similarity search
- **Sentence Transformers** for generating embeddings
- **OpenAI API** for query transformation and recommendation generation
- **FastAPI** for REST API endpoints
- **Datasets library** for loading recipe data

## Code Style Guidelines

### Python Code Style
- Follow PEP 8 standards
- Use type hints for all function parameters and return values
- Use docstrings for all classes and functions
- Prefer async/await for I/O operations
- Use proper error handling with try-catch blocks

### Project Structure
- Keep models in `src/models/`
- Keep services in `src/services/`
- Keep utilities in `src/utils/`
- Keep API routes in `src/api/`
- Keep scripts in `scripts/`
- Keep tests in `tests/`

### Indian Cuisine Context
When working with recipe data, consider:
- **Cuisine Types**: North Indian, South Indian, Gujarati, Bengali, Punjabi, Maharashtrian, Rajasthani, Kerala, Tamil, Andhra, Kashmiri, Coastal
- **Common Ingredients**: turmeric, cumin, coriander, cardamom, garam masala, ghee, curry leaves, mustard seeds, coconut, tamarind
- **Meal Types**: breakfast, lunch, dinner, snacks, desserts, beverages
- **Dietary Preferences**: vegetarian, non-vegetarian, vegan, Jain, gluten-free
- **Cooking Methods**: tandoor, pressure cooking, tempering (tadka), steaming, deep frying

### API Design
- Use RESTful conventions
- Include proper error responses
- Use Pydantic models for request/response validation
- Include comprehensive logging

### Database Operations
- Always use async methods for database operations
- Handle ChromaDB errors gracefully
- Use batch operations when possible for performance
- Include metadata filtering capabilities

### RAG Pipeline
- Transform queries using LLM before embedding
- Generate embeddings for both queries and recipes
- Use vector similarity for initial retrieval
- Apply LLM reasoning for final recommendations
- Include confidence scores and explanations

## Development Practices
- Write unit tests for all service methods
- Use environment variables for configuration
- Log all important operations with appropriate levels
- Handle edge cases and provide fallbacks
- Validate input data thoroughly

## Dependencies Management
- Keep requirements.txt updated
- Use specific version numbers
- Group dependencies by purpose (core, dev, optional)
- Include comments explaining complex dependencies
