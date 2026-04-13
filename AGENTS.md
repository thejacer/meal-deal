# Meal Deal Application - AGENTS.md

## Overview
Weekly meal planning application using AI to generate lunch/dinner meals with leftovers, auth, sharing, and favorites. Built with FastAPI, SQLModel, PostgreSQL backend and React/TypeScript frontend. Full-stack Docker Compose setup.

## Build/Lint/Test Commands

### Local Development (Backend)
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Local Development (Frontend)
```bash
cd frontend && npm run dev        # Vite dev server on port 3010
npm run build                     # Production TypeScript + Vite build
npm run lint                      # ESLint (strict mode, --max-warnings 0)
```

### Docker/Docker-Compose
```bash
docker compose up --build               # Dev (hot-reload backend & frontend)
docker compose --profile prod up        # Production build
docker compose exec backend python app/main.py
docker compose down -v                  # Stop and remove volumes
```

### Lint Commands (Python)
```bash
ruff check .              # Linter (line-length=88, py311, select E,W,F,I,B,C4)
ruff format .             # Formatter (double quotes, space indentation)
mypy .                    # Type checker (strict mode with disallow_untyped_defs)
ruff check . --fix        # Auto-fix issues
```

### Test Commands
```bash
pytest tests/ -v                                # All tests
pytest tests/test_auth_api.py -v                # Single file
pytest tests/test_auth_api.py::test_login_success -v   # Single test function
pytest tests/test_meals_api.py::TestMealsAPI -v # By class
pytest tests/ -k "meal" -v                     # Keyword pattern
pytest tests/ --cov=app --cov-report=html      # Coverage (requires pytest-cov)
```

### Test Configuration
- **Database**: SQLite in-memory (`sqlite://`) patched into `app.core.db` via `/conftest.py`
- **Fixtures**: Root `/conftest.py` auto-patches DB and cleans tables between tests; `tests/conftest.py` provides `db_session`, `_patch_app_db`
- **Async**: `asyncio_mode = "auto"` in pytest config
- Tests exempt from strict mypy (`disallow_untyped_defs = false`)

### MCP Server
Connects to `http://localhost:3000/sse` for Brave search via `mcp>=1.0.0`, `langchain-mcp==0.2.1`.

## Python Code Style Guidelines

### Imports
Use absolute imports, grouped and sorted alphabetically (stdlib → third-party → local):
```python
import os
from datetime import datetime
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException

from app.core.config import get_settings
from app.models.user import User
```

### Formatting (pyproject.toml)
- 4-space indentation, double quotes for strings
- Line length: 88 characters (Ruff)
- Blank lines: one between functions, two between classes/modules

### Type Hints (mypy strict mode)
All functions must have type hints (`disallow_untyped_defs = true`, except tests):
```python
from typing import List, Optional
from sqlmodel import SQLModel, select

class MealCreate(SQLModel):
    name: str
    servings: int

async def get_meals(user_id: int) -> List[Meal]:
    result = await conn.execute(select(Meal).where(Meal.user_id == user_id))
    return list(result.scalars().all())
```

### Naming Conventions
- Files/modules: `snake_case` (`test_auth_api.py`)
- Classes: `PascalCase` (`class UserBase(SQLModel)`)
- Functions/methods: `snake_case` (`def validate_email()`)
- Constants: `UPPER_SNAKE_CASE` (`TEST_DATABASE_URL`)

### Error Handling & Documentation
Use docstrings with Args/Returns/Raises; log errors before raising HTTPException:
```python
from fastapi import HTTPException, status

async def create_meal(data: MealCreate) -> Meal:
    """Create a new meal.
    
    Args:
        data: Meal creation data.
    
    Returns:
        Created meal object.
    
    Raises:
        HTTPException: 400 on validation failure.
    """
    try:
        return await meal_service.create_meal(data)
    except ValidationError as e:
        logger.error(f"Validation failed: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
```

## TypeScript Code Style (Frontend)
- Config: `/frontend/tsconfig.json` enables `strict`, `noUnusedLocals`, `noUnusedParameters`
- Target: ES2020, JSX: `react-jsx`
- Imports: Prefer named imports; group by source (libs, components, hooks, utils)
- Components: Functional with TypeScript interfaces for props

## AI Integration Guidelines

### Supported Providers
- **OpenAI** (`openai>=1.50.0`): Primary meal generation
- **Google Gemini** (`google-generativeai>=0.7.0`): Alternative source
- **Anthropic** (`anthropic>=0.40.0`): Claude support
- **OpenRouter**: Fallback routing across providers
- **llama.cpp**: Local inference via `LLAMACPP_URL=http://localhost:8080`

### MCP Server Integration
```python
from langchain_mcp import MCPServer
mcp_server = MCPServer(url=os.getenv("MCP_SERVER_URL"))
async with mcp_server:
    results = await mcp_server.search("healthy meal ideas")
```

### Best Practices
- Cache AI responses, validate structured outputs, implement fallback chains
- Handle rate limits with exponential backoff, log all AI interactions

## Environment Variables
```bash
DATABASE_URL=postgresql://meal_user:meal_password@localhost:5433/meal_deal_db  # Local port
MCP_SERVER_URL=http://localhost:3000/sse
SECRET_KEY=your-secret-key              # Generate: openssl rand -hex 32
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
OPENAI_API_KEY=sk-...                   # Never commit actual keys
```

## Project Structure
```
meal-deal-app/
├── app/
│   ├── main.py                 # FastAPI entry point
│   ├── api/                    # API layer & routers (routes/, schemas/)
│   ├── core/                   # config, db, security, ai providers, mcp
│   ├── crud/                   # Database operations
│   ├── models/                 # SQLModel database tables
│   └── services/               # Business logic
├── tests/                      # Pytest test suite with fixtures
├── frontend/                   # React + TypeScript + Vite + Tailwind
├── conftest.py                 # Root pytest fixtures (DB patching)
├── docker-compose.yml          # Full-stack compose (postgres, backend, frontend)
├── pyproject.toml              # Ruff, Mypy, Pytest configuration
└── requirements.txt            # Python dependencies
```

## Key Dependencies
- **Core**: fastapi>=0.135.0, uvicorn>=0.41.0, sqlmodel>=0.0.37, pydantic>=2.12.0
- **Database**: asyncpg>=0.29.0, psycopg2-binary>=2.9.9, sqlalchemy[asyncio]>=2.0.48
- **Auth**: python-jose[cryptography]>=3.5.0, passlib[bcrypt]>=1.7.4
- **AI/MCP**: mcp>=1.0.0, langchain>=0.3.0, openai>=1.50.0, anthropic>=0.40.0
- **Testing**: pytest>=9.0.0, pytest-asyncio>=1.3.0, httpx>=0.28.0
- **Quality**: ruff>=0.15.0, mypy>=1.19.0 (strict mode)

## Important Notes
1. Python target version: 3.11
2. Docker: Postgres on port 5433 locally (internal: 5432); frontend dev on 3010
3. Tests use SQLite in-memory via `conftest.py` DB patching
4. Coverage: `pip install pytest-cov` then `pytest tests/ --cov=app --cov-report=html`
5. Never commit API keys; use environment variables
