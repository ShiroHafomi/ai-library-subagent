import logging
from datetime import datetime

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
        logger.exception("Hoàn tác giao dịch trả sách không thành công")


@tool
def find_active_loans(book_title: str = "") -> str:
    """Tra cứu các phiếu mượn đang hoạt động, không lọc theo thành viên."""
    title = book_title.strip()
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)
        sql = (
            "SELECT br.id AS record_id, b.id AS book_id, b.title, "
            "br.borrowed_at, br.due_at FROM borrow_records AS br "
            "JOIN books AS b ON b.id = br.book_id WHERE br.status = 'borrowed'"
        )
        params = ()
        if title:
            sql += " AND b.title LIKE %s"
            params = (f"%{title}%",)
        sql += " ORDER BY br.id LIMIT 20"
        cursor.execute(sql, params)
        records = cursor.fetchall()
    except Exception:
        logger.exception("Tra cứu lượt mượn đang hoạt động không thành công")
        return "Không thể tra cứu lượt mượn lúc này. Vui lòng thử lại sau."
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()

    if not records:
        return "Không tìm thấy lượt mượn đang hoạt động phù hợp."
    return "\n".join(
        f"Mã phiếu: {row['record_id']} | Sách: {row['title']} | "
        f"Mã sách: {row['book_id']} | Ngày mượn: {row['borrowed_at']} | "
        f"Hạn trả: {row['due_at']}"
        for row in records
    )


@tool
def return_book(record_id: StrictInt) -> str:
    """Trả sách theo mã phiếu mượn."""
    if isinstance(record_id, bool) or not isinstance(record_id, int) or record_id <= 0:
        return "Mã phiếu mượn không hợp lệ."

    connection = None
    cursor = None
    try:
        connection = get_connection()
        connection.start_transaction()
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, book_id, status FROM borrow_records WHERE id = %s FOR UPDATE",
            (record_id,),
        )
        record = cursor.fetchone()
        if record is None:
            raise _OperationRejected("Không tìm thấy phiếu mượn.")
        if record["status"] == "returned":
            raise _OperationRejected("Phiếu mượn này đã được trả trước đó.")
        if record["status"] != "borrowed":
            raise _OperationRejected("Phiếu mượn không ở trạng thái đang mượn.")

        cursor.execute("SELECT id, title FROM books WHERE id = %s FOR UPDATE", (record["book_id"],))
        book = cursor.fetchone()
        if book is None:
            raise _OperationRejected("Không tìm thấy sách tương ứng; thao tác đã được hủy.")

        returned_at = datetime.now()
        cursor.execute(
            "UPDATE borrow_records SET status = 'returned', returned_at = %s "
            "WHERE id = %s AND status = 'borrowed'",
            (returned_at, record_id),
        )
        if cursor.rowcount != 1:
            raise _OperationRejected("Phiếu mượn đã được xử lý hoặc không thể cập nhật.")
        cursor.execute(
            "SELECT COUNT(*) AS active_count FROM borrow_records "
            "WHERE book_id = %s AND status = 'borrowed'",
            (record["book_id"],),
        )
        available = cursor.fetchone()["active_count"] == 0
        cursor.execute(
            "UPDATE books SET is_available = %s WHERE id = %s",
            (1 if available else 0, record["book_id"]),
        )
        try:
            connection.commit()
        except Exception:
            logger.exception("Chưa xác định được kết quả xác nhận giao dịch trả sách")
            return "Chưa xác định được kết quả giao dịch trả sách. Vui lòng kiểm tra phiếu trước khi thử lại."
        return (
            "Trả sách thành công!\n"
            f"Mã phiếu mượn: {record_id}\n"
            f"Tên sách: {book['title']}\n"
            f"Ngày trả: {returned_at:%d/%m/%Y}\n"
            "Trạng thái: Đã trả"
        )
    except _OperationRejected as exc:
        if connection is not None:
            _rollback(connection)
        return str(exc)
    except Exception:
        if connection is not None:
            _rollback(connection)
        logger.exception("Thao tác trả sách không thành công")
        return "Có lỗi cơ sở dữ liệu khi thực hiện trả sách; thao tác không thành công."
    finally:
        if cursor is not None:
            try:
                cursor.close()
            except Exception:
                logger.exception("Dọn cursor sau thao tác trả sách không thành công")
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.exception("Dọn kết nối sau thao tác trả sách không thành công")
