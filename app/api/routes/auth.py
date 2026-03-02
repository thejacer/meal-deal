"""
Authentication routes.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
async def root():
    """Root endpoint."""
    return {"message": "Authentication routes"}


@router.post("/register")
async def register():
    """Register a new user."""
    return {"message": "User registered"}


@router.post("/login")
async def login():
    """Login user."""
    return {"message": "User logged in"}


@router.post("/logout")
async def logout():
    """Logout user."""
    return {"message": "User logged out"}
