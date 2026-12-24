"""Safe initial administrator bootstrap CLI (never hardcodes credentials).

Usage (from `backend/`):
    $env:BOOTSTRAP_ADMIN_EMAIL="admin@example.com"
    $env:BOOTSTRAP_ADMIN_NAME="Site Admin"
    $env:BOOTSTRAP_ADMIN_PASSWORD="<strong-password>"
    python scripts/bootstrap_admin.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.models import User  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402


def main() -> int:
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    full_name = os.environ.get("BOOTSTRAP_ADMIN_NAME", "").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "")

    if not email or "@" not in email or not full_name or len(password) < 8:
        print(
            "error: set BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_NAME, and "
            "BOOTSTRAP_ADMIN_PASSWORD (min 8 chars).",
            file=sys.stderr,
        )
        return 2

    session_factory = get_session_factory()
    with session_factory() as db:
        existing = db.execute(select(User.id).where(User.email == email)).scalar_one_or_none()
        if existing is not None:
            print("Admin user already exists for this email; no changes made.")
            return 0
        db.add(
            User(
                full_name=full_name,
                email=email,
                password_hash=hash_password(password),
                role="ADMIN",
                is_active=True,
            )
        )
        db.commit()
    print("Initial ADMIN user created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
