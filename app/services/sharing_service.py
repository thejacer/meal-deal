"""
Sharing service for managing meal sharing between users.

This module provides business logic for meal sharing operations including:
- Creating shares (meal to user or public)
- Listing shares for meal owners and recipients
- Deleting shares/unsharing meals
- Updating permission levels
- Permission validation and ownership checks
"""

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import or_
from sqlmodel import Session, select

from app.core.db import get_session
from app.models.meal import Meal
from app.models.share import Share
from app.models.user import User


class ShareNotFoundError(Exception):
    """Exception raised when a share is not found."""

    def __init__(self, share_id: int) -> None:
        self.share_id = share_id
        super().__init__(f"Share {share_id} not found")


class MealNotOwnerException(Exception):
    """Exception raised when user doesn't own the meal being shared."""

    def __init__(self, meal_id: int, user_id: int) -> None:
        self.meal_id = meal_id
        self.user_id = user_id
        super().__init__(
            f"User {user_id} does not own meal {meal_id} and cannot share it"
        )


class ShareValidationError(Exception):
    """Exception raised for validation errors in sharing."""

    pass


class InvalidPermissionLevel(ShareValidationError):
    """Exception raised for invalid permission levels."""

    def __init__(self, permission_level: str) -> None:
        self.permission_level = permission_level
        super().__init__(
            f"Invalid permission level: '{permission_level}'. "
            f"Must be one of: view, edit, administer"
        )


class RecipientNotFoundException(Exception):
    """Exception raised when a specified recipient user doesn't exist."""

    def __init__(self, user_id: int) -> None:
        self.user_id = user_id
        super().__init__(f"User {user_id} not found")


class DuplicateShareException(Exception):
    """Exception raised when attempting to create a duplicate share."""

    def __init__(self, meal_id: int, recipient_user_id: Optional[int]) -> None:
        self.meal_id = meal_id
        self.recipient_user_id = recipient_user_id
        if recipient_user_id is None:
            super().__init__(f"Meal {meal_id} is already shared publicly")
        else:
            super().__init__(
                f"Meal {meal_id} is already shared with user {recipient_user_id}"
            )


class InsufficientPermissionsException(Exception):
    """Exception raised when user lacks permission for share operation."""

    def __init__(self, required_permission: str = "view") -> None:
        self.required_permission = required_permission
        super().__init__(
            f"Permission '{required_permission}' is required for this operation"
        )


VALID_PERMISSION_LEVELS: List[str] = ["view", "edit", "administer"]

"""Valid permission levels for shares.
- view: Read-only access to meal details
- edit: Can modify meal but not share or delete
- administer: Full control including sharing and deleting
"""


class ShareService:
    """Service class for managing meal shares.

    Provides methods for creating, reading, updating, and deleting meal shares
    with proper validation, ownership checks, and permission management.
    """

    def __init__(self) -> None:
        """Initialize the share service."""
        pass

    def _get_session(self) -> Session:
        """Get a database session.

        Returns:
            A new database session that should be closed after use.
        """
        return next(get_session())

    def _validate_permission_level(self, permission_level: str) -> None:
        """Validate that the provided permission level is valid.

        Args:
            permission_level: The permission level to validate.

        Raises:
            InvalidPermissionLevel: If the permission level is not valid.
        """
        if permission_level not in VALID_PERMISSION_LEVELS:
            raise InvalidPermissionLevel(permission_level)

    def _get_share_by_id(self, share_id: int, session: Session) -> Share:
        """Retrieve a share by its ID.

        Args:
            share_id: The ID of the share to retrieve.
            session: Database session.

        Returns:
            The Share object if found.

        Raises:
            ShareNotFoundError: If no share with the given ID exists.
        """
        share = session.get(Share, share_id)
        if share is None:
            raise ShareNotFoundError(share_id)
        return share

    def _verify_ownership(self, meal_id: int, user_id: int, session: Session) -> None:
        """Verify that the user owns the specified meal.

        Args:
            meal_id: The ID of the meal to verify ownership for.
            user_id: The ID of the claiming user.
            session: Database session.

        Raises:
            MealNotOwnerException: If the user does not own the meal.
        """
        meal = session.get(Meal, meal_id)
        if meal is None or meal.user_id != user_id:
            raise MealNotOwnerException(meal_id, user_id)

    def _verify_recipient_exists(
        self, recipient_user_id: int, session: Session
    ) -> None:
        """Verify that the specified recipient user exists.

        Args:
            recipient_user_id: The ID of the user to verify.
            session: Database session.

        Raises:
            RecipientNotFoundException: If the user doesn't exist.
        """
        user = session.get(User, recipient_user_id)
        if user is None:
            raise RecipientNotFoundException(recipient_user_id)

    def _check_duplicate_share(
        self, meal_id: int, recipient_user_id: Optional[int], session: Session
    ) -> None:
        """Check for existing duplicate shares.

        Args:
            meal_id: The meal ID to check for duplicates.
            recipient_user_id: The recipient user ID (None for public).
            session: Database session.

        Raises:
            DuplicateShareException: If a duplicate share already exists.
        """
        stmt = (
            select(Share)
            .where(Share.meal_id == meal_id)
            .where(Share.recipient_user_id == recipient_user_id)
        )
        existing_share = session.exec(stmt).first()
        if existing_share is not None:
            raise DuplicateShareException(meal_id, recipient_user_id)

    def create_share(
        self,
        meal_id: int,
        shared_by_user_id: int,
        recipient_user_id: Optional[int] = None,
        permission_level: str = "view",
    ) -> Share:
        """Create a new share for a meal.

        Creates a share record allowing the specified recipient (or all users if
        None) to access the meal with the given permission level. The user
        creating the share must own the meal.

        Args:
            meal_id: The ID of the meal to share.
            shared_by_user_id: The ID of the user creating the share (must own meal).
            recipient_user_id: The ID of the user to share with (None for public).
            permission_level: Access level (view/edit/administer). Defaults to "view".

        Returns:
            The created Share object.

        Raises:
            InvalidPermissionLevel: If permission_level is not valid.
            MealNotOwnerException: If shared_by_user_id doesn't own the meal.
            RecipientNotFoundException: If recipient_user_id doesn't exist.
            DuplicateShareException: If share already exists for this combination.
        """
        # Validate permission level first
        self._validate_permission_level(permission_level)

        with self._get_session() as session:
            # Verify meal ownership
            self._verify_ownership(meal_id, shared_by_user_id, session)

            # Verify recipient exists if targeting specific user
            if recipient_user_id is not None:
                self._verify_recipient_exists(recipient_user_id, session)

            # Check for duplicate shares
            self._check_duplicate_share(meal_id, recipient_user_id, session)

            # Create the share record
            share = Share(
                meal_id=meal_id,
                shared_by_user_id=shared_by_user_id,
                recipient_user_id=recipient_user_id,
                permission_level=permission_level,
                created_at=datetime.now(timezone.utc),
            )

            session.add(share)
            session.commit()
            session.refresh(share)

            return share

    def get_meal_shares(self, meal_id: int, user_id: int) -> List[Share]:
        """Get all shares for a specific meal.

        Returns the shares of the specified meal. Only returns full share details
        if the user is the meal owner or one of the recipients.

        Args:
            meal_id: The ID of the meal to get shares for.
            user_id: The ID of the requesting user (for access control).

        Returns:
            List of Share objects for the specified meal.

        Raises:
            ShareNotFoundError: If no share exists for this meal.
        """
        with self._get_session() as session:
            # First check if meal exists and user has access
            shares = session.exec(select(Share).where(Share.meal_id == meal_id)).all()

            # Filter shares based on user access
            visible_shares: List[Share] = []

            for share in shares:
                if (
                    share.shared_by_user_id == user_id
                    or share.recipient_user_id == user_id
                    or share.recipient_user_id is None
                ):
                    visible_shares.append(share)

            return visible_shares

    def get_user_shares(self, user_id: int) -> List[Share]:
        """Get all shares where the user is involved.

        Returns all shares where the user is either the sharer or recipient.

        Args:
            user_id: The ID of the user to get shares for.

        Returns:
            List of Share objects where user is sharer or recipient.
        """
        with self._get_session() as session:
            # Get all shares where user is sharer or recipient
            stmt = select(Share).where(
                or_(
                    Share.shared_by_user_id == user_id,
                    Share.recipient_user_id == user_id,
                )
            )

            result = session.exec(stmt).all()
            return list(result)  # Convert Sequence to List for type checking

    def delete_share(self, share_id: int, user_id: int) -> bool:
        """Delete an existing share.

        Only the meal owner or the sharer can delete a share.

        Args:
            share_id: The ID of the share to delete.
            user_id: The ID of the user attempting deletion.

        Returns:
            True if the share was successfully deleted.

        Raises:
            ShareNotFoundError: If no share with the given ID exists.
            InsufficientPermissionsException: If user cannot delete this share.
        """
        with self._get_session() as session:
            # Get the share
            share = self._get_share_by_id(share_id, session)

            # Only owner of the meal can delete shares
            if share.shared_by_user_id != user_id:
                raise InsufficientPermissionsException("administer")

            session.delete(share)
            session.commit()

            return True

    def update_permission(
        self, share_id: int, user_id: int, new_permission_level: str
    ) -> Share:
        """Update the permission level of an existing share.

        Only the sharer (meal owner who created the share) can update permissions.

        Args:
            share_id: The ID of the share to update.
            user_id: The ID of the user attempting the update.
            new_permission_level: The new permission level to set.

        Returns:
            The updated Share object.

        Raises:
            ShareNotFoundError: If no share with the given ID exists.
            InvalidPermissionLevel: If new_permission_level is not valid.
            InsufficientPermissionsException: If user cannot update this share.
        """
        # Validate permission level first
        self._validate_permission_level(new_permission_level)

        with self._get_session() as session:
            # Get the share
            share = self._get_share_by_id(share_id, session)

            # Only the sharer can update permissions
            if share.shared_by_user_id != user_id:
                raise InsufficientPermissionsException("edit")

            # Update the permission level
            share.permission_level = new_permission_level
            session.add(share)
            session.commit()
            session.refresh(share)

            return share

    def unshare(
        self, meal_id: int, recipient_user_id: Optional[int], user_id: int
    ) -> bool:
        """Remove a share for a specific meal and recipient.

        Convenience method to remove a share by meal/recipient rather than share ID.
        Only the meal owner can unshare.

        Args:
            meal_id: The ID of the meal to unshare.
            recipient_user_id: The recipient to unshare with (None for public).
            user_id: The ID of the user attempting to unshare.

        Returns:
            True if a share was found and removed.

        Raises:
            MealNotOwnerException: If user doesn't own the meal.
            ShareNotFoundError: If no matching share exists.
        """
        with self._get_session() as session:
            # Verify ownership first
            self._verify_ownership(meal_id, user_id, session)

            # Find the specific share
            stmt = (
                select(Share)
                .where(Share.meal_id == meal_id)
                .where(Share.recipient_user_id == recipient_user_id)
            )
            share = session.exec(stmt).first()

            if share is None:
                raise ShareNotFoundError(-1)  # Generic error since share ID unknown

            session.delete(share)
            session.commit()

            return True


# Create singleton instance for dependency injection
share_service = ShareService()
