"""
Authentication service for user management.
"""

from typing import Optional

from app.core.security import create_access_token, get_password_hash, verify_password


class AuthService:
    """Authentication service for user operations."""

    def __init__(self) -> None:
        """Initialize auth service with in-memory storage."""
        self.users: dict = {}  # In-memory storage for development/testing
        self.token_counter = 0

    def authenticate(self, email: str, plain_password: str) -> dict:
        """Authenticate user credentials and return access token.

        Args:
            email: User email address.
            plain_password: Plain text password for verification.

        Returns:
            Dictionary containing authentication result with token.
        """
        if not email or not plain_password:
            raise ValueError("Email and password required")

        # Check user exists in our mock database
        if email not in self.users:
            raise ValueError("Invalid credentials")

        stored_pw = self.users[email]["password"]
        if not verify_password(plain_password, stored_pw):
            raise ValueError("Invalid credentials")

        user_id = hash(email) % 1000000 + 1
        # Generate real JWT token
        token_data = create_access_token({"sub": str(user_id)})

        return {
            "access_token": token_data["access_token"],
            "token_type": token_data["token_type"],
            "user_id": user_id,
            "message": "Authentication successful",
        }

    def register(self, user_data: dict) -> dict:
        """Register a new user.

        Args:
            user_data: Dictionary containing email and password.

        Returns:
            Dictionary with user_id on success.

        Raises:
            ValueError: If validation fails or user already exists.
        """
        email = user_data.get("email", "").lower()
        password = user_data.get("password", "")

        # Validate input
        if not email or "@" not in email:
            raise ValueError("Invalid email format")

        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters")

        # Check if already registered
        if email in self.users:
            raise ValueError("Email already registered")

        # Store user with hashed password
        hashed_password = get_password_hash(password)
        self.users[email] = {"password": hashed_password, "is_active": True}

        return {
            "user_id": hash(email) % 1000000 + 1,
            "message": "User registered successfully",
        }

    def validate_token(self, token: str) -> Optional[dict]:
        """Validate token and extract user info.

        Args:
            token: Token string to validate.

        Returns:
            Dictionary with email if valid, None otherwise.
        """
        if not token or not isinstance(token, str):
            return None

        # Extract email from simulated token format "fake_token_email_123"
        parts = token.split("_")
        if len(parts) >= 4 and parts[0] == "fake_token":
            email = parts[1]
            if email in self.users:
                return {"email": email, "user_id": hash(email) % 1000000 + 1}

        return None

    def create_session_token(self, user_email: str) -> str:
        """Create a session token for successful login.

        Args:
            user_email: Email of authenticated user.

        Returns:
            Token string.
        """
        self.token_counter += 1
        return f"session_{user_email}_{self.token_counter}"
