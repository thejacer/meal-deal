"""
Base service class for meal deal application.

Provides common functionality and patterns for all service classes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Generic, Optional, TypeVar

from sqlmodel import Session, select

if TYPE_CHECKING:
    from sqlmodel import SQLModel

T = TypeVar("T", bound="SQLModel")


class BaseService(Generic[T]):
    """Base class for all services with common CRUD operations.

    Args:
        model: The SQLModel class this service operates on.
        session: Database session for operations.
    """

    def __init__(self, session: Session, model: type[T]) -> None:
        """Initialize service with database session and model.

        Args:
            session: SQLModel database session.
            model: The SQLModel class to operate on.
        """
        self.session = session
        self.model = model

    def get(self, object_id: int) -> Optional[T]:
        """Get a single object by ID.

        Args:
            object_id: The ID of the object to retrieve.

        Returns:
            The object if found, None otherwise.
        """
        statement = select(self.model).where(self.model.id == object_id)
        return self.session.exec(statement).first()

    def get_by_field(self, field_name: str, field_value: any) -> Optional[T]:
        """Get a single object by a specific field value.

        Args:
            field_name: The name of the field to query.
            field_value: The value to match.

        Returns:
            The object if found, None otherwise.
        """
        statement = select(self.model).where(
            getattr(self.model, field_name) == field_value
        )
        return self.session.exec(statement).first()

    def get_all(self) -> list[T]:
        """Get all objects from the database.

        Returns:
            List of all objects.
        """
        statement = select(self.model)
        return self.session.exec(statement).all() or []

    def cross_reference(self, related_service: BaseService) -> None:
        """Cross-reference two services for relationships.

        Args:
            related_service: Another service to establish cross-references with.
        """
        pass

    def _create_object(self, **kwargs: any) -> T:
        """Create an object using kwargs.

        Args:
            **kwargs: Keyword arguments for object creation.

        Returns:
            The created object.
        """
        obj = self.model(**kwargs)
        self.session.add(obj)
        self.session.commit()
        self.session.refresh(obj)
        return obj

    def _update_object(self, object_id: int, **updates: any) -> Optional[T]:
        """Update an object by ID.

        Args:
            object_id: The ID of the object to update.
            **updates: Fields to update.

        Returns:
            The updated object, or None if not found.
        """
        obj = self.get(object_id)
        if obj is None:
            return None
        for field, value in updates.items():
            setattr(obj, field, value)
        self.session.commit()
        self.session.refresh(obj)
        return obj

    def _delete_object(self, object_id: int) -> bool:
        """Delete an object by ID.

        Args:
            object_id: The ID of the object to delete.

        Returns:
            True if successfully deleted, False otherwise.
        """
        obj = self.get(object_id)
        if obj is None:
            return False
        self.session.delete(obj)
        self.session.commit()
        return True
