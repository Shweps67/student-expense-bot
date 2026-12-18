"""Inline-кнопки."""
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .config import CATEGORIES, CATEGORY_EMOJI


def expense_keyboard(expense_id: int, ask_category: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    if ask_category:
        for i, cat in enumerate(CATEGORIES):
            kb.button(text=f"{CATEGORY_EMOJI[cat]} {cat}", callback_data=f"cat:{expense_id}:{i}")
    kb.button(text="↩️ Отменить", callback_data=f"del:{expense_id}")
    kb.adjust(*([3, 3, 3, 1] if ask_category else [1]))
    return kb.as_markup()


def history_keyboard(rows) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for r in rows:
        kb.button(text=f"🗑 {r['amount']:.0f} ₽ · {r['comment'] or r['category']}"[:40],
                  callback_data=f"del:{r['id']}")
    kb.adjust(1)
    return kb.as_markup()
