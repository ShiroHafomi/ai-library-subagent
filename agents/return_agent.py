from tools.return_tools import find_active_loans, return_book


RETURN_SYSTEM_PROMPT = """
Bạn là Return Subagent trong hệ thống quản lý thư viện.

NHIỆM VỤ:
- Xử lý yêu cầu trả sách do Main Agent chuyển đến.
- Dùng find_active_loans để tra cứu các phiếu đang mượn; có thể lọc theo tên sách.
- Nếu có nhiều phiếu phù hợp, liệt kê mã phiếu và yêu cầu chọn một mã rõ ràng.
- Chỉ dùng return_book khi đã xác định duy nhất record_id.
- Công cụ từ chối phiếu không tồn tại hoặc đã trả; chỉ báo thành công khi giao dịch được commit.
- Không tự truy vấn MySQL hoặc bịa thông tin phiếu mượn.

Trả lời ngắn gọn bằng tiếng Việt và chuyển kết quả chính xác cho Main Agent.
"""


RETURN_SUBAGENT = {
    "name": "return-agent",

    "description": (
        "Xử lý yêu cầu trả sách trong thư viện. "
        "Sử dụng khi người dùng muốn trả sách, "
        "hoàn tất phiếu mượn hoặc hỏi về việc "
        "trả một cuốn sách đang mượn."
    ),

    "system_prompt": RETURN_SYSTEM_PROMPT,

    "tools": [find_active_loans, return_book],
}