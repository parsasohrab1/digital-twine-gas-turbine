"""One-shot, idempotent demo database bootstrap.

Creates the minimal MySQL schema the backend needs for authentication
(`users`, `user_sessions`) and seeds a single demo admin account from
environment variables. Safe to run repeatedly (IF NOT EXISTS / IGNORE).

Usage (inside the compose stack):
    docker compose exec backend python scripts/init_demo_db.py
or locally:
    python scripts/init_demo_db.py

Env vars: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_DATABASE
          DEMO_ADMIN_USER (default: demo_admin)
          DEMO_ADMIN_PASSWORD (default: DemoAdmin2026!)
"""

import os
import sys

import bcrypt
import pymysql

TABLES = [
    """
    CREATE TABLE IF NOT EXISTS users (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) NOT NULL UNIQUE,
        email VARCHAR(120) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        role ENUM('admin','engineer','operator','viewer') NOT NULL DEFAULT 'viewer',
        is_active TINYINT(1) NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) CHARACTER SET utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS user_sessions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        token_hash VARCHAR(255) NOT NULL,
        expires_at DATETIME NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    ) CHARACTER SET utf8mb4
    """,
]


def main() -> int:
    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_DATABASE", "compressor_db"),
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            for ddl in TABLES:
                cur.execute(ddl)
            username = os.getenv("DEMO_ADMIN_USER", "demo_admin")
            password = os.getenv("DEMO_ADMIN_PASSWORD", "DemoAdmin2026!")
            pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            cur.execute(
                "INSERT IGNORE INTO users (username, email, password_hash, role, is_active)"
                " VALUES (%s, %s, %s, 'admin', 1)",
                (username, f"{username}@demo.local", pw_hash),
            )
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM users")
            print(f"Demo DB ready. users rows: {cur.fetchone()['n']}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
