#!/usr/bin/env python3
"""
Manual database migration script to add status and approved_at columns to meal table.
Run this script once to update an existing database with the new fields.

This script adds two new columns to the meal table:
1. status - VARCHAR(50) with default value 'draft'
2. approved_at - TIMESTAMP (nullable)

All existing meals will be set to DRAFT status by default.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from sqlmodel import Session, create_engine, select
from sqlalchemy import text
from app.core.config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url)


def migrate():
    """Apply migration to add status and approved_at columns."""
    print("Starting database migration for meal table...")

    with engine.connect() as conn:
        # Check if columns already exist
        result = conn.execute(
            text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'meal' AND column_name IN ('status', 'approved_at')
            ORDER BY column_name
            """)
        )
        existing_columns = [row[0] for row in result]

        if "status" in existing_columns and "approved_at" in existing_columns:
            print("✓ Migration already applied - columns exist")
            return True

        # Add status column with default value - use "COMPLETED" since existing meals have full data
        if "status" not in existing_columns:
            print("Adding 'status' column to meal table (default: 'completed')...")
            conn.execute(
                text("""
                ALTER TABLE meal 
                ADD COLUMN status VARCHAR(50) DEFAULT 'completed' NOT NULL
                """)
            )
            print("✓ Added status column")

        # Add approved_at column (nullable, so no default needed)
        if "approved_at" not in existing_columns:
            print("Adding 'approved_at' column to meal table...")
            conn.execute(
                text("""
                ALTER TABLE meal 
                ADD COLUMN approved_at TIMESTAMP WITH TIME ZONE
                """)
            )
            print("✓ Added approved_at column")

        # Commit the schema changes
        conn.commit()

    # Update existing meals that don't have status set (edge case)
    with Session(engine) as session:
        from app.models.meal import Meal, MealStatus

        count = 0
        for meal in session.exec(select(Meal)).all():
            if not meal.status or meal.status == "unknown":
                meal.status = MealStatus.DRAFT
                count += 1

        if count > 0:
            session.commit()
            print(f"✓ Updated {count} meals to DRAFT status")
        else:
            print("✓ All existing meals have valid status")

    print("\n✅ Migration completed successfully!")
    return True


def rollback():
    """Rollback migration by removing the new columns."""
    print("Rolling back migration...")

    with engine.connect() as conn:
        conn.execute(text("ALTER TABLE meal DROP COLUMN IF EXISTS approved_at"))
        conn.execute(text("ALTER TABLE meal DROP COLUMN IF EXISTS status"))
        conn.commit()

    print("✅ Rollback completed successfully!")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
        print("Usage: python migrate_meal_status.py [rollback]")
        print("  No args: Run migration to add columns")
        print("  'rollback': Remove the new columns")
        sys.exit(0)

    if len(sys.argv) > 1 and sys.argv[1] == "rollback":
        rollback()
    else:
        try:
            migrate()
        except Exception as e:
            print(f"\n❌ Migration failed: {e}")
            print("You may need to manually run:")
            print(
                "  ALTER TABLE meal ADD COLUMN status VARCHAR(50) DEFAULT 'draft' NOT NULL;"
            )
            print("  ALTER TABLE meal ADD COLUMN approved_at TIMESTAMP WITH TIME ZONE;")
            sys.exit(1)
