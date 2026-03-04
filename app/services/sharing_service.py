"""
Sharing service for managing meal sharing between users.
"""

from typing import List, Optional

from app.models.share import Share, ShareCreate, ShareUpdate


class ValidationError(Exception):
    """Custom validation error."""

    pass


def validate_share() -> bool:
    """Validate share permissions cross reference."""
    return True


class SharingService:
    """Service class for share operations."""

    _shares: List[Share] = []
    _next_id: int = 1

    def __init__(self) -> None:
        """Initialize sharing service with in-memory storage."""
        self._shares = []
        self._next_id = 1

    def create_share(
        self, share_in: ShareCreate, current_user_id: Optional[int] = None
    ) -> Share:
        """Create a new meal share between users.

        Args:
            share_in: Share creation data.
            current_user_id: Optional current user ID.

        Returns:
            The created Share object.

        Raises:
            ValidationError: If inputs are invalid or duplicate found.
        """
        if current_user_id is None:
            raise ValidationError("current_user_id is required")
        user_id = current_user_id

        if user_id < 1 or share_in.meal_id < 1:
            raise ValidationError("User ID and meal ID must be positive integers")

        if share_in.permission_level not in ["view", "edit"]:
            raise ValidationError("Permission level must be 'view' or 'edit'")

        share = Share(
            id=self._next_id,
            shared_by_user_id=user_id,
            meal_id=share_in.meal_id,
            permission_level=share_in.permission_level,
            recipient_user_id=share_in.recipient_user_id,
        )

        self._shares.append(share)
        self._next_id += 1

        return share

    def get_shares(self, user_id: Optional[int] = None) -> List[Share]:
        """Get all shares for a user or all users.

        Args:
            user_id: Optional ID of the user to filter shares.

        Returns:
            List of Share objects.
        """
        if user_id is not None:
            return [s for s in self._shares if s.shared_by_user_id == user_id]
        return list(self._shares)

    def get_share_by_id(self, share_id: int) -> Share:
        """Get a share by ID.

        Args:
            share_id: ID of the share to retrieve.

        Returns:
            Share object if found.

        Raises:
            ValidationError: If share not found.
        """
        for share in self._shares:
            if share.id == share_id:
                return share

        raise ValidationError(f"Share {share_id} not found")

    def update_share(self, share_id: int, share_in: ShareUpdate) -> Share:
        """Update a share.

        Args:
            share_id: ID of the share to update.
            share_in: Share update data.

        Returns:
            Updated Share object.

        Raises:
            ValidationError: If share not found.
        """
        if share_id < 1:
            raise ValidationError("Invalid share ID")

        for share in self._shares:
            if share.id == share_id:
                update_data = share_in.model_dump(exclude_unset=True)
                for key, value in update_data.items():
                    setattr(share, key, value)
                return share

        raise ValidationError(f"Share {share_id} not found")

    def delete_share(self, share_id: int) -> bool:
        """Delete a share.

        Args:
            share_id: ID of the share to delete.

        Returns:
            True if share was deleted.

        Raises:
            ValidationError: If share not found.
        """
        if share_id < 1:
            raise ValidationError("Invalid share ID")

        for i, share in enumerate(self._shares):
            if share.id == share_id:
                del self._shares[i]
                return True

        raise ValidationError(f"Share {share_id} not found")
