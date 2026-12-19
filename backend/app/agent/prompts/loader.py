from functools import lru_cache
from pathlib import Path

PROMPT_VERSION = "v1.0"
_PROMPTS_DIR = Path(__file__).resolve().parent


@lru_cache
def get_socratic_prompt() -> str:
    return (_PROMPTS_DIR / "socratic_tutor.md").read_text(encoding="utf-8").strip()
