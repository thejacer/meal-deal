"""
API dependencies for meal deal application.
"""



async def get_current_user(request_id: int = 1) -> int:
    """Get the current authenticated user ID.

    Returns:
        User ID as int.
    """
    return request_id
