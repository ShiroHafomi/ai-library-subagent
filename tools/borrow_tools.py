import logging
from datetime import datetime, timedelta

from langchain_core.tools import tool
from pydantic import StrictInt

from database.connection import get_connection

logger = logging.getLogger(__name__)


class _OperationRejected(Exception):
    pass


def _rollback(connection):
    try:
        connection.rollback()
    except Exception:
        logger.exception("Hoàn tác giao dịch mượn sách không thành công")


@tool
def borrow_book(book_id: StrictInt) -> str:
    """Mượn sách theo mã; phiếu được ghi nhận không gắn tài khoản thành viên."""
    if isinstance(book_id, bool) or not isinstance(book_id, int) or book_id <= 0:
        return "Mã sách không hợp lệ."

    connection = None
    cursor = None
    try:
        connection = get_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, title, is_available FROM books WHERE id = %s FOR UPDATE",
            (book_id,),
        )
        book = cursor.fetchone()
        if book is None:
            raise _OperationRejected("Không tìm thấy sách.")
        if not book["is_available"]:
            raise _OperationRejected(f"Sách '{book['title']}' hiện không thể mượn.")

        borrowed_at = datetime.now()
        due_at = borrowed_at + timedelta(days=14)
        cursor.execute(
            """
            INSERT INTO borrow_records (
                member_id, book_id, borrowed_at, due_at, status
            ) VALUES (NULL, %s, %s, %s, 'borrowed')
            """,
            (book_id, borrowed_at, due_at),
        )
        record_id = cursor.lastrowid
        cursor.execute("UPDATE books SET is_available = 0 WHERE id = %s", (book_id,))
        if cursor.rowcount != 1:
            raise _OperationRejected("Không thể cập nhật trạng thái sách; giao dịch đã được hủy.")

        try:
            connection.commit()
        except Exception:
            logger.exception("Chưa xác định được kết quả xác nhận giao dịch mượn sách")
            return "Chưa xác định được kết quả giao dịch mượn sách. Vui lòng kiểm tra phiếu trước khi thử lại."
        return (
            "Mượn sách thành công!\n"
            f"Mã phiếu mượn: {record_id}\n"
            f"Sách: {book['title']}\n"
            f"Ngày mượn: {borrowed_at:%d/%m/%Y}\n"
            f"Hạn trả: {due_at:%d/%m/%Y}"
        )
    except _OperationRejected as exc:
        if connection is not None:
            _rollback(connection)
        return str(exc)
    except Exception:
        if connection is not None:
            _rollback(connection)
        logger.exception("Thao tác mượn sách không thành công")
        return "Có lỗi cơ sở dữ liệu khi thực hiện mượn sách; giao dịch không thành công."
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                logger.exception("Dọn cursor sau thao tác mượn sách không thành công")
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.exception("Dọn kết nối sau thao tác mượn sách không thành công")
