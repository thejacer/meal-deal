"""
Migration 004 — Add week_start and share_token to week_plan.

week_start  DATE        ISO Monday of the calendar week for the plan.
share_token VARCHAR(64) Random URL-safe token set when the user shares a plan.

Also back-fills week_start for existing plans using their created_at date.
"""

import sys
import os

# Allow running as a script from the project root
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from datetime import timedelta
from sqlalchemy import text
from app.core.db import engine


def run() -> None:
    with engine.connect() as conn:
        # Add week_start column (nullable)
        try:
            conn.execute(text("ALTER TABLE week_plan ADD COLUMN week_start DATE"))
            print("Added week_start column.")
        except Exception as e:
            if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
                print("week_start column already exists — skipping.")
            else:
                raise

        # Add share_token column (nullable, unique)
        try:
            conn.execute(
                text(
                    "ALTER TABLE week_plan ADD COLUMN share_token VARCHAR(64) UNIQUE"
                )
            )
            print("Added share_token column.")
        except Exception as e:
            if "already exists" in str(e).lower() or "duplicate column" in str(e).lower():
                print("share_token column already exists — skipping.")
            else:
                raise

        # Back-fill week_start for existing rows using created_at
        # weekday() Monday=0 … Sunday=6; subtract to reach Monday
        conn.execute(
            text(
                """
                UPDATE week_plan
                SET week_start = DATE_TRUNC('week', created_at)::DATE
                WHERE week_start IS NULL AND created_at IS NOT NULL
                """
            )
        )
        print("Back-filled week_start for existing plans.")

        conn.commit()
        print("Migration 004 complete.")


if __name__ == "__main__":
    run()
