"""
Plan Modifier service for AI meal planning modifiers.

Manages user-created plan modifier badges that can be applied
to meal plan generations.
"""

from typing import List, Optional

from sqlmodel import Session, select

from app.models.plan_modifier import PlanModifier


class ValidationError(Exception):
    """Custom validation error for service layer."""

    pass


class PlanModifierNotFoundError(ValidationError):
    """Exception raised when modifier is not found."""

    def __init__(self, modifier_id: int) -> None:
        self.modifier_id = modifier_id
        super().__init__(f"Plan modifier {modifier_id} not found")


class PlanModifierService:
    """Service class for managing plan modifiers with database persistence."""

    def __init__(self, session: Session) -> None:
        """Initialize plan modifier service with database session.

        Args:
            session: SQLModel database session for queries.
        """
        self.session = session

    def create_modifier(
        self,
        user_id: int,
        text: str,
        color: str = "#ec4899",
    ) -> PlanModifier:
        """Create a new plan modifier.

        Args:
            user_id: ID of the user creating the modifier.
            text: Modifier text (e.g., "no meat on Fridays").
            color: Hex color code for badge display.

        Returns:
            The created PlanModifier object.

        Raises:
            ValidationError: If text is empty or invalid parameters provided.
        """
        if not text or len(text.strip()) == 0:
            raise ValidationError("Text is required and cannot be empty")

        if len(text) > 255:
            raise ValidationError("Text must not exceed 255 characters")

        modifier = PlanModifier(
            user_id=user_id,
            text=text,
            color=color,
        )

        self.session.add(modifier)
        self.session.commit()
        self.session.refresh(modifier)

        return modifier

    def get_modifier_by_id(self, modifier_id: int, user_id: int) -> PlanModifier:
        """Get a single modifier by ID.

        Args:
            modifier_id: Modifier ID to retrieve.
            user_id: Owner of the modifier.

        Returns:
            The PlanModifier object.

        Raises:
            PlanModifierNotFoundError: If modifier not found or wrong user.
        """
        statement = select(PlanModifier).where(
            PlanModifier.id == modifier_id,
            PlanModifier.user_id == user_id,
        )
        modifier = self.session.exec(statement).first()

        if modifier is None:
            raise PlanModifierNotFoundError(modifier_id)

        return modifier

    def get_user_modifiers(self, user_id: int) -> List[PlanModifier]:
        """Get all modifiers for a specific user.

        Args:
            user_id: ID of the user to filter by.

        Returns:
            List of PlanModifier objects for that user.
        """
        statement = select(PlanModifier).where(PlanModifier.user_id == user_id)
        return list(self.session.exec(statement).all())

    def update_modifier(
        self,
        modifier_id: int,
        user_id: int,
        text: Optional[str] = None,
        color: Optional[str] = None,
    ) -> PlanModifier:
        """Update a modifier by ID.

        Args:
            modifier_id: ID of the modifier to update.
            user_id: Owner of the modifier.
            text: New modifier text (optional).
            color: New color code (optional).

        Returns:
            The updated PlanModifier object.

        Raises:
            PlanModifierNotFoundError: If modifier not found.
            ValidationError: If text is empty or invalid parameters provided.
        """
        modifier = self.get_modifier_by_id(modifier_id, user_id)

        if text is not None:
            if len(text.strip()) == 0:
                raise ValidationError("Text cannot be empty")
            if len(text) > 255:
                raise ValidationError("Text must not exceed 255 characters")
            modifier.text = text

        if color is not None:
            modifier.color = color

        self.session.add(modifier)
        self.session.commit()
        self.session.refresh(modifier)

        return modifier

    def delete_modifier(self, modifier_id: int, user_id: int) -> PlanModifier:
        """Delete a modifier by ID.

        Args:
            modifier_id: ID of the modifier to delete.
            user_id: Owner of the modifier.

        Returns:
            The deleted PlanModifier object.

        Raises:
            PlanModifierNotFoundError: If modifier not found.
        """
        modifier = self.get_modifier_by_id(modifier_id, user_id)

        self.session.delete(modifier)
        self.session.commit()

        return modifier


def get_plan_modifier_service(session: Session) -> PlanModifierService:
    """Factory function to create a PlanModifierService with the given session.

    Use with FastAPI Depends:
        @router.get("/modifiers")
        def list_modifiers(
            service: PlanModifierService = Depends(get_plan_modifier_service_dep),
        ):
            ...
    """
    return PlanModifierService(session)


def get_plan_modifier_service_dep(session: Session) -> PlanModifierService:
    """Dependency for FastAPI to inject PlanModifierService."""
    return PlanModifierService(session)


__all__ = [
    "PlanModifierService",
    "get_plan_modifier_service",
    "get_plan_modifier_service_dep",
    "ValidationError",
    "PlanModifierNotFoundError",
]
