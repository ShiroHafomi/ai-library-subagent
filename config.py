import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
POLICY_FILE = BASE_DIR / "data" / "policy.md"

load_dotenv(ENV_FILE, override=True)


def get_api_key() -> str:
    api_key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Không tìm thấy NVIDIA_API_KEY trong .env.")
    return api_key


def get_model_name() -> str:
    # Có thể đổi trong .env theo model được bật trên NVIDIA API Catalog.
    return os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")


def create_model():
    from langchain_nvidia_ai_endpoints import ChatNVIDIA

    get_api_key()  # Validate that NVIDIA_API_KEY is configured in the environment.
    return ChatNVIDIA(
        model=get_model_name(),
        max_completion_tokens=4096,
        timeout=120,
    )


def get_memory_user_id() -> str:
    """Get the user ID for memory operations."""
    user_id = os.getenv("LIBRARY_USER_ID", "").strip()
    if not user_id or user_id == "default-user":
        raise RuntimeError("Truy cập bộ nhớ dài hạn bị từ chối: cần LIBRARY_USER_ID riêng cho người dùng đã xác thực.")
    return user_id
