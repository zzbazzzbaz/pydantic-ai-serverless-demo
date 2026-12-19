from pydantic_ai import CallDeferred


def ask_understanding_quiz(
    question: str,
    options: list[str],
    hint: str | None = None,
) -> str:
    """向学生发起一道互动选择题以检验理解，暂停等待学生在前端作答。

    Args:
        question: 清晰的题干描述。
        options: 2 到 4 个选项文本列表。
        hint: 可选的启发式提示（不直接暴露答案）。
    """
    raise CallDeferred
