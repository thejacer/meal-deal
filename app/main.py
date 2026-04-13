"""
Main FastAPI application for meal deal.
"""

import logging

from fastapi import FastAPI

from app.api.main import api_router
from app.core.config import get_settings
from app.core.db import create_db_and_tables
from app.core.scheduler import get_scheduler

# Ensure application-level loggers emit at INFO so scheduler/service activity
# is visible in container logs alongside SQLAlchemy's own output.
logging.basicConfig(level=logging.INFO)
for _name in ("app.core.scheduler", "app.services.ai_meal_planner", "app.core.ai"):
    logging.getLogger(_name).setLevel(logging.INFO)

settings = get_settings()


app = FastAPI(
    title=settings.app_name,
    debug=settings.debug,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.on_event("startup")
async def startup_event():
    """Initialize application on startup."""
    create_db_and_tables()

    # Start the background scheduler for automated meal plan generation
    scheduler = get_scheduler()
    scheduler.start()


@app.on_event("shutdown")
async def shutdown_event():
    """Clean up on application shutdown."""
    scheduler = get_scheduler()
    scheduler.shutdown()


# Include routers
app.include_router(api_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Welcome to Meal Deal App"}
