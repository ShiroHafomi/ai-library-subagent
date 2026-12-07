import re
from pathlib import Path

from database.connection import get_connection

MIGRATION_DIR = Path(__file__).resolve().parent / "migrations"


def _apply_circulation_migration(cursor) -> None:
    migration_path = MIGRATION_DIR / "001_create_member_borrow_tables.sql"
    migration_sql = migration_path.read_text(encoding="utf-8")
    migration_sql = re.sub(r"(?m)^\s*--.*$", "", migration_sql)

    for statement in migration_sql.split(";"):
        statement = statement.strip()
        if statement:
            cursor.execute(statement)


def _allow_anonymous_borrow_records(cursor) -> None:
    cursor.execute("SHOW COLUMNS FROM borrow_records LIKE 'member_id'")
    column = cursor.fetchone()
    if column is None:
        return
    is_not_nullable = (
        column.get("Null") == "NO" if isinstance(column, dict) else column[2] == "NO"
    )
    if is_not_nullable:
        migration_path = MIGRATION_DIR / "003_allow_anonymous_borrow_records.sql"
        migration_sql = migration_path.read_text(encoding="utf-8")
        migration_sql = re.sub(r"(?m)^\s*--.*$", "", migration_sql)
        cursor.execute(migration_sql.strip().rstrip(";"))


def initialize_database() -> None:
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS books (
                id INT AUTO_INCREMENT PRIMARY KEY,
                title VARCHAR(255) NOT NULL,
                author VARCHAR(255) NOT NULL,
                category VARCHAR(255) NOT NULL,
                is_available BOOLEAN NOT NULL DEFAULT TRUE
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS user_memories (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id VARCHAR(255) NOT NULL,
                memory_key VARCHAR(255) NOT NULL,
                memory_value TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY unique_user_memory (user_id, memory_key)
            )
            """
        )
        _apply_circulation_migration(cursor)
        _allow_anonymous_borrow_records(cursor)
        connection.commit()
    finally:
        cursor.close()
        connection.close()
