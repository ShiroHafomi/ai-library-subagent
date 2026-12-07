import logging
import uuid

from agents.main_agent import create_library_agent
from cli_transaction_flow import (
    _extract_borrow_title,
    _is_quoted_borrow_title,
    _invoke_agent,
    _search_books_by_title,
    _transaction_intent,
)
from config import create_model
from database.init_db import initialize_database

logger = logging.getLogger(__name__)


def main() -> None:
    try:
        initialize_database()
        agent = create_library_agent(create_model())
    except Exception:
        logger.exception("Khởi động trợ lý thư viện không thành công.")
        print("AI: Không thể khởi động ứng dụng. Vui lòng kiểm tra cấu hình.")
        return

    thread_id = str(uuid.uuid4())
    agent_config = {"configurable": {"thread_id": thread_id}}
    print("Trợ lý thư viện đã sẵn sàng.")
    print("Lệnh: /new = hội thoại mới | /exit = thoát")

    while True:
        try:
            user_input = input("\nBạn: ").strip()
        except EOFError:
            break
        command = user_input.lower()
        if command in {"/exit", "exit", "quit"}:
            print("AI: Tạm biệt!")
            break
        if command == "/new":
            thread_id = str(uuid.uuid4())
            agent_config = {"configurable": {"thread_id": thread_id}}
            print("AI: Đã bắt đầu một hội thoại mới.")
            continue
        if not user_input:
            continue
        if user_input.startswith("/"):
            print("AI: Lệnh không hợp lệ.")
            continue

        intent = _transaction_intent(user_input)
        title = _extract_borrow_title(user_input)
        if title is not None and (
            not title.isdecimal() or _is_quoted_borrow_title(user_input)
        ) and (intent is None or intent[1] is None):
            try:
                matches = _search_books_by_title(title)
            except Exception:
                logger.exception("Tra cứu sách theo tên không thành công")
                print("AI: Không thể tra cứu sách lúc này. Vui lòng thử lại sau.")
                continue
            normalized_title = " ".join(title.casefold().split())
            exact_matches = [
                book for book in matches
                if " ".join(book["title"].casefold().split()) == normalized_title
            ]
            if len(exact_matches) == 1:
                book = exact_matches[0]
                if not book["is_available"]:
                    print(f"AI: Sách '{book['title']}' (mã {book['id']}) hiện không có sẵn.")
                    continue
                intent = ("borrow", book["id"])
            elif not matches:
                print(f"AI: Không tìm thấy sách phù hợp với tên '{title}'.")
                continue
            else:
                print("AI: Có nhiều sách khớp; vui lòng chọn mã sách cụ thể:")
                for book in matches:
                    availability = "Có sẵn" if book["is_available"] else "Đang được mượn"
                    print(f"- Mã {book['id']} | {book['title']} | {book['author']} | {availability}")
                continue

        if intent is not None:
            action, resource_id = intent
            if action == "return" and resource_id is None:
                request = user_input
            elif resource_id is None:
                print("AI: Vui lòng nêu rõ một mã sách hoặc mã phiếu mượn.")
                continue
            else:
                action_text = "mượn sách" if action == "borrow" else "trả phiếu mượn"
                request = f"Thực hiện yêu cầu {action_text} mã số {resource_id}."
        else:
            request = user_input

        try:
            _invoke_agent(agent, request, agent_config)
        except Exception:
            logger.exception("Xử lý yêu cầu của trợ lý thư viện không thành công")
            print("AI: Đã xảy ra lỗi khi xử lý yêu cầu. Vui lòng thử lại sau.")


if __name__ == "__main__":
    main()

