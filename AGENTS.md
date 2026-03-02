# Meal Deal Application - AGENTS.md

## Overview
Weekly meal planning application using AI to generate lunch and dinner meals with support for leftovers, user authentication, meal sharing, and favorites management.

## Build/Lint/Test Commands

### Development Setup
```bash
# Install dependencies
pip install -r requirements.txt

# Run development server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Lint Commands
```bash
# Run linting
ruff check .

# Run type checking
mypy .

# Run both
ruff check . && mypy .
```

### Test Commands
```bash
# Run all tests
pytest tests/ -v

# Run a single test file
pytest tests/test_meal_planner.py -v

# Run a single test function
pytest tests/test_meal_planner.py::test_function_name -v

# Run tests with coverage
pytest tests/ --cov=. --cov-report=html

# Run specific test by keyword
pytest tests/ -k "meal" -v

# Run with verbose output and capture logs
pytest tests/ -v -s --log-cli-level=INFO
```

### MCP Server Configuration
Connects to MCP server at `http://192.168.1.198:3000/sse` for Brave web search capabilities.

## Code Style Guidelines

### Imports
- Use absolute imports (e.g., `from app.models import Meal`)
- Group imports in three sections: standard library, third-party, local
- Import order: alphabetical within each group
- Example:
```python
import os
from typing import List, optional

import fastapi
from pydantic import basemodel

from app.models import meal
from app.services import meal_service
```

### Formatting
- Use 4-space indentation
- Maximum line length: 88 characters (Black standard)
- One statement per line
- Empty lines: one for methods/functions, two for modules/classes

### Type Hints
- Use type hints for all function arguments and return values
- Use `List`, `Dict`, `Optional` from `typing` module
- Use Pydantic models for data structures
- Example:
```python
def get_meals(user_id: int) -> List[Meal]:
    return [meal async for meal in Meal.query.filter_by(user_id=user_id)]
```

### Naming Conventions
- Files: lowercase with underscores (e.g., `meal_planner.py`)
- Classes: PascalCase (e.g., `MealPlanner`)
- Functions/Methods: lowercase with underscores (e.g., `generate_weekly_menu`)
- Constants: uppercase with underscores (e.g., `MAX_MEALS_PER_WEEK`)

### Error Handling
- Use try/except for expected failures
- Use assertions for debugging/invariant checks
- Log errors with appropriate level (info, warning, error)
- Example:
```python
try:
    result = await meal_service.create_meal(data)
except ValidationError as e:
    logger.error(f"Failed to create meal: {e}")
    raise
```

### Documentation
- Use docstrings for all public functions and classes
- Follow Google or NumPy style for docstrings
- Example:
```python
def generate_meal_plan(user_id: int) -> dict:
    """Generate a meal plan for the specified user.
    
    Args:
        user_id: The ID of the user to generate the plan for.
    
    Returns:
        A dictionary containing the meal plan data.
    """
    # Implementation
```

## AI Integration Guidelines

### Brave MCP Server
- Use Brave search via MCP for meal ideas and recipes
- Cache results to minimize API calls
- Handle rate limits appropriately

### AI Processing
- Hybrid approach: local inference + cloud APIs
- Validate AI outputs before returning results
- Handle AI errors gracefully with fallbacks
- Log AI interactions for analytics

### Meal Planning Workflow
1. Generate weekly menu using AI
2. Pass each meal to AI for detailed planning
3. Generate instructions and ingredients
4. Support leftovers configuration
5. Allow user favorites integration

## Project Structure
```
app/
    ├── __init__.py
    ├── main.py
    ├── api/
    ├── models/
    ├── services/
    └── tests/
```

## Dependencies
- FastAPI
- Pydantic
- SQLAlchemy
- Pytest
- Ruff
- MyPy
- Uvicorn

## Environment Variables
- `DATABASE_URL`: Database connection string
- `MCP_SERVER_URL`: MCP server URL for Brave search
- `API_KEYS`: API keys for external services