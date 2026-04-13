"""Migration: Remove MealPlanSchedule, add auto-gen fields to user_ai_config."""

import logging
import os
from sqlmodel import SQLModel, create_engine, select, text

logger = logging.getLogger(__name__)


def migrate(database_url: str) -> None:
    """Run the migration.

    Args:
        database_url: PostgreSQL connection string.
    """
    # Convert asyncpg to psycopg2 for sync operations
    sync_url = database_url.replace("postgresql+asyncpg://", "postgresql://")

    engine = create_engine(sync_url)

    with engine.begin() as conn:
        # Step 1: Add new columns to user_ai_config if they don't exist
        logger.info("Adding auto-generation columns to user_ai_config...")

        try:
            conn.execute(
                text("""
                ALTER TABLE user_ai_config 
                ADD COLUMN IF NOT EXISTS auto_generation_enabled BOOLEAN DEFAULT FALSE;
            """)
            )
            logger.info("Added auto_generation_enabled column")
        except Exception as e:
            logger.warning(f"Could not add auto_generation_enabled: {e}")

        try:
            conn.execute(
                text("""
                ALTER TABLE user_ai_config 
                ADD COLUMN IF NOT EXISTS auto_gen_leftovers_count INTEGER DEFAULT 2;
            """)
            )
            logger.info("Added auto_gen_leftovers_count column")
        except Exception as e:
            logger.warning(f"Could not add auto_gen_leftovers_count: {e}")

        try:
            conn.execute(
                text("""
                ALTER TABLE user_ai_config 
                ADD COLUMN IF NOT EXISTS auto_gen_favorites_count INTEGER DEFAULT 1;
            """)
            )
            logger.info("Added auto_gen_favorites_count column")
        except Exception as e:
            logger.warning(f"Could not add auto_gen_favorites_count: {e}")

        try:
            conn.execute(
                text("""
                ALTER TABLE user_ai_config 
                ADD COLUMN IF NOT EXISTS auto_gen_auto_approve BOOLEAN DEFAULT TRUE;
            """)
            )
            logger.info("Added auto_gen_auto_approve column")
        except Exception as e:
            logger.warning(f"Could not add auto_gen_auto_approve: {e}")

        # Step 2: Check if meal_plan_schedule table exists and migrate data
        table_exists = conn.execute(
            text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'meal_plan_schedule'
            )
        """)
        ).scalar()

        if table_exists:
            logger.info("Found meal_plan_schedule table - migrating existing data...")

            # Copy settings from schedule to user_ai_config for users with is_scheduled=True
            conn.execute(
                text("""
                UPDATE user_ai_config uac
                SET 
                    auto_generation_enabled = TRUE,
                    auto_gen_leftovers_count = COALESCE(mps.leftovers_count, 2),
                    auto_gen_favorites_count = COALESCE(mps.favorites_count, 1),
                    auto_gen_auto_approve = COALESCE(mps.auto_approve, TRUE)
                FROM meal_plan_schedule mps
                WHERE uac.user_id = mps.user_id 
                  AND mps.is_scheduled = TRUE;
            """)
            )

            # Drop the schedule table
            conn.execute(text("DROP TABLE IF EXISTS meal_plan_schedule"))
            logger.info("Dropped meal_plan_schedule table")
        else:
            logger.info("meal_plan_schedule table does not exist - skipping migration")

    logger.info("Migration completed successfully")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    db_url = os.getenv(
        "DATABASE_URL",
        "postgresql://meal_user:meal_password@localhost:5433/meal_deal_db",
    )
    migrate(db_url)
