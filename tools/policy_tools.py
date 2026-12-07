"""LangChain tool that reads the library rules from data/policy.md."""
from langchain_core.tools import tool

from config import POLICY_FILE


@tool
def answer_policy(question: str) -> str:
    """Return the current library policy text as evidence for an answer."""
    try:
        policy = POLICY_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "Không tìm thấy tài liệu nội quy data/policy.md."
    except (OSError, UnicodeError):
        return "Không thể đọc tài liệu nội quy data/policy.md."

    if not policy:
        return "Tài liệu nội quy đang trống."
    return f"Nguồn: data/policy.md\n\n{policy}"
