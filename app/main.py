"""
Main FastAPI application for meal deal.
"""

from fastapi import FastAPI

from app.api.main import api_router
from app.core.config import get_settings
from app.core.db import create_db_and_tables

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


# Include routers
app.include_router(api_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Welcome to Meal Deal App"}
