from deepagents import create_deep_agent
from langgraph.checkpoint.memory import InMemorySaver

from agents.book_agent import create_book_subagent
from agents.borrow_agent import create_borrow_subagent
from agents.policy_agent import POLICY_SUBAGENT
from agents.return_agent import RETURN_SUBAGENT
from tools.book_tools import create_book_sql_tools
from tools.memory_tools import read_memory, save_memory


MAIN_SYSTEM_PROMPT = """
Bạn là Main Agent, trợ lý điều phối thư viện. Trả lời bằng tiếng Việt, ngắn gọn, dựa trên dữ liệu công cụ.

- Dùng lịch sử hội thoại để hiểu tham chiếu; hỏi lại khi chưa rõ.
- Tìm sách/tác giả/thể loại/tình trạng: delegate book-agent, không tự bịa. Nội quy: delegate policy-agent, chỉ dựa trên tài liệu data/policy.md và luôn giữ trích dẫn nguồn data/policy.md trong câu trả lời.
- Với yêu cầu mượn sách, trước tiên delegate book-agent để xác định sách; hỏi lại nếu kết quả chưa duy nhất, rồi chuyển book_id đã chọn cho borrow-agent. Không tự tra cứu database. Giao các yêu cầu trả sách cho return-agent.
- Với mượn sách, yêu cầu một mã sách rõ ràng. Với trả sách, có thể tra cứu phiếu đang mượn theo tên qua return-agent; nếu có nhiều phiếu phù hợp thì hỏi chọn, không tự chọn. Công cụ kiểm tra trạng thái và ghi giao dịch trực tiếp; chỉ thông báo thành công khi công cụ xác nhận giao dịch đã COMMIT.
- Dùng memory chỉ cho sở thích ổn định cần cá nhân hóa; chỉ lưu khi được yêu cầu rõ hoặc người dùng chủ động nêu thông tin ổn định. Không dùng memory thay inventory, nội quy hoặc dữ liệu tạm thời; không tự truy cập database.
- Khi cần nhiều chuyên gia, chỉ delegate phần cần thiết rồi tổng hợp ngắn gọn.
""".strip()


def create_library_agent(model):
    # Short-term memory: tồn tại trong RAM trong thời gian process đang chạy.
    checkpointer = InMemorySaver()
    book_sql_tools = create_book_sql_tools(model)
    return create_deep_agent(
        model=model,
        tools=[read_memory, save_memory],
        system_prompt=MAIN_SYSTEM_PROMPT,
        subagents=[
            create_book_subagent(book_sql_tools),
            POLICY_SUBAGENT,
            create_borrow_subagent(),
            RETURN_SUBAGENT,
        ],
        checkpointer=checkpointer,
    )
