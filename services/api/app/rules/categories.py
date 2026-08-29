from __future__ import annotations

from app.constants import ALLOWED_CATEGORIES


def is_allowed_category(category: str) -> bool:
    return category in ALLOWED_CATEGORIES
