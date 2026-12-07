from contextlib import closing

from langchain_core.tools import tool

from config import get_memory_user_id
from database.connection import get_connection


@tool
def read_memory(query: str) -> str:
    """Search the current user's saved memories."""
    query = query.strip()
    if not query:
        return "Vui lòng nhập nội dung tìm kiếm bộ nhớ."

    try:
        user_id = get_memory_user_id()
    except RuntimeError as exc:
        return str(exc)

    sql = """
        SELECT memory_key, memory_value
        FROM user_memories
        WHERE user_id = %s AND memory_value LIKE %scho
        ORDER BY updated_at DESC
        LIMIT 5
    """
    try:
        with closing(get_connection()) as connection:
            with closing(connection.cursor(dictionary=True)) as cursor:
                cursor.execute(sql, (user_id, f"%{query}%"))
                rows = cursor.fetchall()
    except Exception:
        return "Hiện không thể đọc bộ nhớ. Vui lòng thử lại sau."

    if not rows:
        return f"Không tìm thấy bộ nhớ phù hợp với '{query}'."
    return "\n\n---\n\n".join(
        f"Khóa: {row['memory_key']}\nNội dung: {row['memory_value']}" for row in rows
    )


@tool
def save_memory(memory_key: str, memory_value: str) -> str:
    """Save or update a memory for the current user."""
    memory_key = memory_key.strip()
    memory_value = memory_value.strip()
    if not memory_key:
        return "Khóa bộ nhớ không được để trống."
    if not memory_value:
        return "Nội dung bộ nhớ không được để trống."

    try:
        user_id = get_memory_user_id()
    except RuntimeError as exc:
        return str(exc)

    sql = """
        INSERT INTO user_memories (user_id, memory_key, memory_value)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE
            memory_value = VALUES(memory_value),
            updated_at = CURRENT_TIMESTAMP
    """
    try:
        with closing(get_connection()) as connection:
            with closing(connection.cursor(dictionary=True)) as cursor:
                cursor.execute(sql, (user_id, memory_key, memory_value))
                connection.commit()
    except Exception:
        return "Hiện không thể lưu bộ nhớ. Vui lòng thử lại sau."

    return f"Đã lưu bộ nhớ với khóa '{memory_key}'."
