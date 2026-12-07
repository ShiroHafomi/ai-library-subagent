import os
import re
import sys
import mysql.connector
from langchain_core.callbacks import UsageMetadataCallbackHandler

_MAX_RESOURCE_ID = 2_147_483_647

def _parse_resource_id(value: str) -> int | None:
    if not value.isascii() or not value.isdecimal() or len(value) > 10:
        return None
    resource_id = int(value)
    return resource_id if 0 < resource_id <= _MAX_RESOURCE_ID else None

def extract_text(message) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            item if isinstance(item, str) else item.get("text", "")
            for item in content
            if isinstance(item, str)
            or (isinstance(item, dict) and item.get("type") == "text")
        )
    return str(content)

def _transaction_intent(text: str):
    lowered = text.lower()
    borrow_text = re.sub(r"\b(?:phiếu|lượt|đang)\s+mượn\b", "", lowered)
    return_text = re.sub(r"\b(?:trả\s+lời|tra\s+cứu)\b", "", lowered)
    has_borrow = bool(re.search(r"(?<!\w)(?:mượn|muon|borrow)(?!\w)", borrow_text))
    has_return = bool(re.search(r"(?<!\w)(?:trả|tra|return)(?!\w)", return_text))
    if has_borrow == has_return:
        return None

    # Permit only explicitly recognized harmless context before the command;
    # arbitrary prefixes could make a hypothetical/example sound executable.
    command_text = lowered.rsplit(",", 1)[-1].strip()
    context_text = lowered[: -len(command_text)].rstrip(" ,") if command_text != lowered else ""
    if context_text and context_text not in {
        "tôi đang ở thư viện",
        "tôi đã đăng nhập",
    }:
        return None

    # Past/in-progress narration and requests about another person are not commands.
    if re.search(r"\b(?:đã|vừa|từng|đang|sẽ|used to|already)\b", command_text):
        return None
    if re.match(r"\s*(?:bạn|anh|chị|ông|bà|they|he|she)\b", command_text):
        return None

    # Questions, hypothetical requests, and explicit negations must never write.
    if "?" in lowered or re.search(
        r"\b(?:có thể|được không|có nên|liệu|nếu|giả sử|if|suppose|"
        r"can i|could i|may i|should i|would i|do not|don't)\b",
        lowered,
    ):
        return None
    if re.search(
        r"\b(?:không|chẳng|đừng|chưa|not)\b(?:\s+\w+){0,4}\s+"
        r"\b(?:mượn|muon|borrow|trả|tra|return)\b",
        lowered,
    ):
        return None

    action = "borrow" if has_borrow else "return"
    if action == "borrow":
        resource_pattern = (
            r"(?<!\w)(?:(?:(?:quyển|cuốn)\s+)?sách\s+(?:có\s+)?mã\s+(?:là\s+)?|"
            r"mã\s+sách|sách|(?:quyển|cuốn)(?:\s+(?:số|mã|#))?|book)\s*"
            r"(?:(?:số|mã|#)\s*)?(\d+)(?!\w)"
        )
    else:
        resource_pattern = (
            r"(?<!\w)(?:mã\s+phiếu|phiếu(?:\s+mượn)?|lượt\s+mượn|"
            r"loan|record)\s*(?:(?:số|mã|#)\s*)?(\d+)(?!\w)"
        )
    numbers = re.findall(resource_pattern, lowered)
    if len(numbers) != 1:
        return action, None
    if len(numbers[0]) > 10:
        return action, None
    action_word = r"(?:mượn|muon|borrow)" if action == "borrow" else r"(?:trả|tra|return)"
    resource_words = (
        r"(?:(?:(?:quyển|cuốn)\s+)?sách\s+(?:có\s+)?mã\s+(?:là\s+)?|"
        r"mã\s+sách|sách|(?:quyển|cuốn)(?:\s+(?:số|mã|#))?|book)"
        if action == "borrow"
        else r"(?:mã\s+phiếu|phiếu(?:\s+mượn)?|lượt\s+mượn|loan|record)"
    )
    command_pattern = (
        rf"\s*(?:xác\s+nhận\s+)?(?:(?:(?:cho\s+)?tôi\s+(?:muốn\s+)?)|hãy\s+)?{action_word}\s+"
        rf"{resource_words}\s*(?:(?:số|mã|#)\s*)?{re.escape(numbers[0])}"
        rf"\s*[.!]?\s*"
    )
    if not re.fullmatch(command_pattern, command_text):
        return None

    # Any bare numeric borrow reference is ambiguous with a numeric book title.
    # Require an explicit ID marker before granting transaction authority.
    if action == "borrow" and not re.search(
        rf"(?:(?:(?:quyển|cuốn)\s+)?sách\s+(?:có\s+)?mã\s+(?:là\s+)?|"
        rf"mã\s+sách|(?:quyển|cuốn)\s+(?:số|mã|#)\s*|"
        rf"(?:sách|book)\s+(?:số|mã|#))\s*{re.escape(numbers[0])}(?!\w)",
        lowered,
    ):
        return action, None

    return action, _parse_resource_id(numbers[0])

def _is_quoted_borrow_title(text: str) -> bool:
    match = re.fullmatch(
        r"\s*(?:(?:cho\s+tôi\s+(?:muốn\s+)?)|(?:tôi\s+muốn\s+)|hãy\s+)"
        r"(?:mượn|muon|borrow)\s+(?:(?:(?:quyển|cuốn)\s+sách|quyển|cuốn|sách|book)\s+)?(.+?)\s*[.!]*\s*",
        text,
        re.IGNORECASE,
    )
    if match is None:
        return False
    raw_title = match.group(1).strip()
    quote_pairs = {"'": "'", '"': '"', "“": "”", "‘": "’"}
    return raw_title[:1] in quote_pairs and raw_title[-1:] == quote_pairs[raw_title[0]]


def _has_multiple_explicit_resource_references(text: str) -> bool:
    reference_pattern = (
        r"(?<!\w)(?:"
        r"(?:(?:quyển|cuốn)\s+)?sách(?:\s+(?:có\s+)?(?:mã(?:\s+là)?|số|#))?|"
        r"mã(?:\s+sách)?|số|#|(?:book\s+)?id|"
        r"(?:quyển|cuốn)(?:\s+sách)?(?:\s+(?:số|mã|#|thứ))?|"
        r"book(?:\s+(?:no\.?|#))?"
        r")\s*\d+(?!\w)"
    )
    return len(re.findall(reference_pattern, text, re.IGNORECASE)) > 1


def _extract_borrow_title(text: str) -> str | None:
    """Return a bounded title from an unambiguous borrow-by-title request."""
    match = re.fullmatch(
        r"\s*(?:(?:cho\s+tôi\s+(?:muốn\s+)?)|(?:tôi\s+muốn\s+)|hãy\s+)"
        r"(?:mượn|muon|borrow)\s+(?:(?:(?:quyển|cuốn)\s+sách|quyển|cuốn|sách|book)\s+)?(.+?)\s*[.!]*\s*",
        text,
        re.IGNORECASE,
    )
    if match is None:
        return None

    raw_title = match.group(1).strip()
    quote_pairs = {"'": "'", '"': '"', "“": "”", "‘": "’"}
    has_opening_quote = raw_title[:1] in quote_pairs
    is_quoted = has_opening_quote and raw_title[-1:] == quote_pairs[raw_title[0]]
    quote_characters = set("'\"“”‘’")
    if has_opening_quote and not is_quoted:
        return None
    interior = raw_title[1:-1] if is_quoted else raw_title
    quote_syntax = re.sub(r"(?<=\w)['’‘](?=\w)", "", interior)
    if is_quoted:
        matching_delimiters = {raw_title[0], quote_pairs[raw_title[0]]}
        if any(character in matching_delimiters for character in quote_syntax):
            return None
    elif any(character in quote_characters for character in quote_syntax):
        return None
    title = raw_title[1:-1] if is_quoted else raw_title
    title = " ".join(title.split())
    if (
        not title
        or (not is_quoted and title.casefold() in {"sách", "book", "quyển", "cuốn", "quyển sách", "cuốn sách"})
        or (not is_quoted and _has_multiple_explicit_resource_references(text))
        or len(title) > 120
        or any(ord(character) < 32 for character in title)
        or any(character in title for character in "%_")
        or (not is_quoted and "?" in title)
        or (not is_quoted and re.search(r"\b(?:và|hoặc|hay|and|or)\b", title, re.IGNORECASE))
        or (
            not is_quoted
            and re.search(
                r"(?:\b(?:không|chứ|nhỉ|hả|à)(?:\s+(?:ạ|nhỉ|vậy|ta|thế))?|"
                r"\b(?:có\s+)?được\s+(?:không|chứ|chăng)(?:\s+(?:ạ|nhỉ|vậy|ta|thế|hả))?)"
                r"(?:\s+(?:bạn|anh|chị|em|ông|bà)(?:\s+ơi)?|\s+ơi)?"
                r"(?:\s+(?:ạ|nhỉ|vậy|ta|thế|hả))?$|"
                r"\bnhư\s+(?:thế\s+)?nào|\bra\s+sao|\bở\s+đâu|\bbao\s+giờ|"
                r"\bkhi\s+nào|\bai|\bgì|\bnào|\bbao\s+nhiêu|\btại\s+sao|\bvì\s+sao$",
                title,
                re.IGNORECASE,
            )
        )
        or (not is_quoted and re.search(
            r"\d\s*(?:,|/|&|và|hoặc|hay|and|or)\s*\d", title, re.IGNORECASE
        ))
    ):
        return None
    return title


def _search_books_by_title(title: str) -> list[dict]:
    """Look up title matches using the separately provisioned read-only account."""
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 120
        or any(character in title for character in "%_")
    ):
        raise ValueError("Tên sách tìm kiếm không hợp lệ.")

    normalized_title = " ".join(title.split())
    escaped_tokens = [token.replace("!", "!!") for token in normalized_title.split()]
    like_pattern = "%" + "%".join(escaped_tokens) + "%"

    user = os.getenv("DB_READONLY_USER")
    password = os.getenv("DB_READONLY_PASSWORD")
    database = os.getenv("DB_NAME")
    if not user or not password or not database:
        raise RuntimeError("Thiếu cấu hình tài khoản chỉ đọc để tra cứu sách.")

    connection = None
    cursor = None
    try:
        connection = mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "3306")),
            user=user,
            password=password,
            database=database,
        )
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, title, author, category, is_available "
            "FROM books WHERE title LIKE %s ESCAPE '!' ORDER BY id LIMIT 20",
            (like_pattern,),
        )
        return cursor.fetchall()
    except mysql.connector.Error as exc:
        raise RuntimeError("Không thể truy cập danh mục sách.") from exc
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None:
            connection.close()


def _transaction_offer(text: str):
    """Extract one explicit, unambiguous circulation offer the user can accept."""
    lowered = text.lower()
    if lowered.count("?") != 1:
        return None
    question_prefix, question_suffix = lowered.split("?", 1)
    if question_suffix.strip():
        return None
    question_text = re.sub(r"\bno\.(?=\s*\d)", "no", question_prefix)
    sentence_boundary = max(question_text.rfind("."), question_text.rfind("!"))
    preamble = question_text[: sentence_boundary + 1].strip()
    question = question_text[sentence_boundary + 1 :].strip()
    if re.search(r"\b(?:không|chẳng|đừng|chưa|not|don't|do not)\s+(?:có\s+)?(?:muốn|muon|want|would you like)\b", question):
        return None

    if re.search(r"\b(?:bạn|anh|chị)\s+(?:có\s+)?(?:muốn|xác\s+nhận)\s+mượn\b|\b(?:would you like|do you want) to borrow\b", question):
        action = "borrow"
        resource_pattern = (
            r"(?<!\w)(?:mã\s*(?:sách\s*)?|sách\s*(?:số|mã|#)\s*|"
            r"(?:quyển|cuốn)\s+sách\s*(?:số|mã|#)\s*|"
            r"quyển\s*(?:số|mã|#)\s*|cuốn\s*(?:số|mã|#)\s*|"
            r"book\s*(?:no\.?|#)\s*)(\d+)(?!\w)"
        )
    elif re.search(r"\b(?:bạn|anh|chị)\s+(?:có\s+)?muốn\s+(?:trả)\b|\b(?:would you like|do you want) to return\b", question):
        action = "return"
        resource_pattern = (
            r"(?<!\w)(?:mã\s+phiếu\s*|phiếu(?:\s+mượn)?\s*(?:(?:số|mã|#)\s*)?|"
            r"lượt\s+mượn\s*|loan\s*(?:(?:id|no\.?|#)\s*)?|record\s*(?:(?:id|no\.?|#)\s*)?)(\d+)(?!\w)"
        )
    else:
        return None

    # Preceding agent prose is not authorization context. Permit only one narrow,
    # factual inventory/result sentence before the offer; reject conditions,
    # hypotheticals, retractions, and arbitrary prose.
    inventory_preamble = None
    preamble_is_safe = not preamble
    if preamble:
        inventory_match = re.fullmatch(
            r"(?:sách|cuốn sách)\s+(?:mã\s+(\d+)\s+)?"
            r"(?:đang\s+có\s+sẵn|có\s+sẵn|còn\s+sẵn|is\s+available|available)\s*[.!]",
            preamble,
        )
        transaction_result = re.fullmatch(
            r"đã\s+(?:mượn\s+sách\s+mã\s+\d+|trả\s+(?:phiếu(?:\s+mượn)?|loan)\s+(?:số\s+)?\d+)"
            r"(?:\s+(?:thành\s+công|successfully))?\s*[.!]",
            preamble,
        )
        if inventory_match:
            preamble_is_safe = True
            if inventory_match.group(1):
                inventory_preamble = _parse_resource_id(inventory_match.group(1))
                if inventory_preamble is None:
                    return action, None
        elif transaction_result:
            preamble_is_safe = True
    if "/" in question:
        return (action, None) if re.search(r"\d+\s*/\s*\d+", question) else None
    if re.search(r"\d+\s*,\s*\d+", question):
        return action, None
    if "," in question or re.search(
        r"\b(?:và|hoặc|hay|or|and)\b|&|\bthay\s+(?:vì|cho)\b|"
        r"\brather\s+than\b|\binstead(?:\s+of)?\b",
        question,
    ):
        return None
    resource_matches = list(re.finditer(resource_pattern, question))
    if len(resource_matches) != 1:
        return action, None
    if not preamble_is_safe:
        return None
    resource_match = resource_matches[0]
    resource_id = _parse_resource_id(resource_match.group(1))
    if resource_id is None:
        return action, None
    intro_pattern = (
        r"(?:bạn|anh|chị)\s+(?:có\s+)?(?:muốn|xác\s+nhận)\s+mượn\s+|"
        r"(?:would you like|do you want) to borrow\s+"
        if action == "borrow"
        else r"(?:bạn|anh|chị)\s+(?:có\s+)?muốn\s+trả\s+|"
        r"(?:would you like|do you want) to return\s+"
    )
    if not re.fullmatch(intro_pattern, question[:resource_match.start()]):
        return None
    suffix_pattern = r"\s*(?:không(?:\s+ạ)?|ạ)?\s*"
    if not re.fullmatch(suffix_pattern, question[resource_match.end():]):
        return None
    if not 0 < resource_id <= 2_147_483_647:
        return action, None
    if inventory_preamble is not None and (
        action != "borrow" or inventory_preamble != resource_id
    ):
        return action, None
    return action, resource_id

def _invoke_agent(agent, user_text, agent_config):
    callback = UsageMetadataCallbackHandler()
    result = agent.invoke(
        {"messages": [{"role": "user", "content": user_text}]},
        config={**agent_config, "callbacks": [callback]},
    )
    for model_name, usage in callback.usage_metadata.items():
        print(
            "[Thống kê token] "
            f"mô hình={model_name} "
            f"đầu vào={usage.get('input_tokens')} "
            f"đầu ra={usage.get('output_tokens')}",
            file=sys.stderr,
        )
    response_text = extract_text(result["messages"][-1])
    print(f"AI: {response_text}")
    return response_text
