from pydantic import BaseModel, Field
from pydantic_ai import CallDeferred


class QuizInput(BaseModel):
    question: str = Field(min_length=1, description="清晰的题干描述")
    options: list[str] = Field(min_length=2, max_length=4, description="2 到 4 个选项文本列表")
    hint: str | None = Field(default=None, description="可选的启发式提示（不直接暴露答案）")


def ask_understanding_quiz(quiz: QuizInput) -> None:
    """向学生发起一道互动选择题以检验理解，暂停等待学生在前端作答。"""
    raise CallDeferred(kind="question")
