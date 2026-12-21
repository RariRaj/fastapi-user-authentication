import argparse
import sqlite3

from contextlib import closing
from pathlib import Path

DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "users.db"
)

def update_user_status(
    email: str,
    is_active: bool
) -> None:

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    with closing(sqlite3.connect(DATABASE_PATH)) as db:

        cursor = db.execute(
            """
            UPDATE users
            SET is_active = ?
            WHERE email = ?
            """,
            (int(is_active), email.lower())
        )

        if cursor.rowcount != 1:
            db.rollback()
            print("User not found. No changes made.")
            return

        db.commit()

        account_status = (
            "active" if is_active else "inactive"
        )

        print(
            f"Account {email} is now {account_status}."
        )

def main():

    parser = argparse.ArgumentParser(
        description="Manage local user account status"
    )

    parser.add_argument(
        "email",
        help="Email address of the registered user"
    )

    parser.add_argument(
        "action",
        choices=["activate", "deactivate"],
        help="Account action to perform"
    )

    args = parser.parse_args()

    update_user_status(
        email=args.email,
        is_active=args.action == "activate"
    )

if __name__ == "__main__":
    main()