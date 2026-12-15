"""
Create the first admin user from environment variables.
Never commits credentials — passwords come only from env / interactive prompt.
"""

from __future__ import annotations

import getpass
import os
import sys

from dotenv import load_dotenv

load_dotenv()

# Ensure auth module can load
if not os.getenv("JWT_SECRET_KEY"):
    os.environ["JWT_SECRET_KEY"] = "bootstrap-temporary-key-not-for-runtime-use-32c"


def main() -> int:
    from backend.core.user_manager import UserManager

    username = os.getenv("ADMIN_USERNAME") or input("Admin username: ").strip()
    email = os.getenv("ADMIN_EMAIL") or input("Admin email: ").strip()
    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Admin password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords do not match", file=sys.stderr)
            return 1

    if len(password) < 12:
        print("Password must be at least 12 characters", file=sys.stderr)
        return 1

    um = UserManager()
    user_id = um.create_user(username, email, password, role="admin")
    if not user_id:
        print("Failed to create admin (user may already exist)", file=sys.stderr)
        return 1
    print(f"Admin user created: id={user_id} username={username}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
