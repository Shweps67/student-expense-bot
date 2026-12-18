"""Обработчики команд и сообщений."""
import csv
import io
from datetime import timedelta
from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from . import db
from .config import CATEGORIES, CATEGORY_EMOJI
from .keyboards import expense_keyboard, history_keyboard
from .parser import normalize_category, parse_expense
from .stats import (budget_status, build_report, category_warning, fmt, now_local, status_text)

router = Router()

HELP = (
    "Я помогаю вести учёт расходов и считаю, сколько можно тратить в день.\n\n"
    "<b>Как записать трату</b>\n"
    "Просто напиши сообщение: <code>кофе 150</code>, <code>такси 320</code>, "
    "<code>500 кино</code>, <code>вчера обед 280</code>. Можно несколько трат, каждую с новой строки. "
    "Суммы пиши без пробелов (1500 или 1.5к).\n\n"
    "<b>Команды</b>\n"
    "/budget 30000 — месячный бюджет\n"
    "/left — сколько осталось и безопасный лимит на день\n"
    "/today, /week, /month — отчёты с графиками\n"
    "/limit еда 8000 — лимит на категорию (0 — убрать), /limit — показать лимиты\n"
    "/history — последние траты (можно удалить)\n"
    "/export — выгрузка всех трат в CSV\n"
    "/categories — список категорий"
)


def _parse_amount(text: str):
    try:
        value = float(text.replace(",", ".").replace(" ", ""))
    except ValueError:
        return None
    return value if 0 <= value <= 10_000_000 else None


@router.message(CommandStart())
async def cmd_start(message: Message):
    db.init_db()
    await message.answer("👋 Привет! Я бот для учёта студенческих расходов.\n\n" + HELP +
                         "\n\nНачни с бюджета: <code>/budget 30000</code>")


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(HELP)


@router.message(Command("categories"))
async def cmd_categories(message: Message):
    await message.answer("Категории:\n" + "\n".join(f"{CATEGORY_EMOJI[c]} {c}" for c in CATEGORIES) +
                         "\n\nМожно указать категорию словом: <code>обед 300 еда</code>")


@router.message(Command("budget"))
async def cmd_budget(message: Message, command: CommandObject):
    value = _parse_amount(command.args or "")
    if not value:
        current = db.get_budget(message.from_user.id)
        text = "Укажи сумму: <code>/budget 30000</code>"
        if current:
            text += f"\nСейчас бюджет: {fmt(current)}"
        await message.answer(text)
        return
    db.set_budget(message.from_user.id, value)
    st = budget_status(message.from_user.id, now_local())
    await message.answer(f"✅ Месячный бюджет: <b>{fmt(value)}</b>\n\n{status_text(st)}")


@router.message(Command("left"))
async def cmd_left(message: Message):
    st = budget_status(message.from_user.id, now_local())
    await message.answer(status_text(st))


@router.message(Command("limit"))
async def cmd_limit(message: Message, command: CommandObject):
    uid = message.from_user.id
    args = (command.args or "").split()
    if len(args) < 2:
        limits = db.get_limits(uid)
        if limits:
            lines = [f"{CATEGORY_EMOJI[c]} {c}: {fmt(v)}" for c, v in limits.items()]
            await message.answer("Лимиты на месяц:\n" + "\n".join(lines) +
                                 "\n\nИзменить: <code>/limit еда 8000</code>")
        else:
            await message.answer("Лимитов пока нет. Пример: <code>/limit еда 8000</code>")
        return
    category, value = normalize_category(args[0]), _parse_amount(args[1])
    if not category or value is None:
        await message.answer("Формат: <code>/limit еда 8000</code> (список категорий: /categories)")
        return
    db.set_limit(uid, category, value)
    if value == 0:
        await message.answer(f"Лимит по категории «{category}» убран.")
    else:
        await message.answer(f"✅ Лимит по категории «{category}»: {fmt(value)} в месяц")


@router.message(Command("today", "week", "month"))
async def cmd_report(message: Message, command: CommandObject):
    period = command.command
    text, chart = build_report(message.from_user.id, period, now_local())
    if chart:
        await message.answer_photo(BufferedInputFile(chart, filename=f"{period}.png"), caption=text[:1000])
        if len(text) > 1000:
            await message.answer(text)
    else:
        await message.answer(text)


@router.message(Command("history"))
async def cmd_history(message: Message):
    rows = db.last_expenses(message.from_user.id, 10)
    if not rows:
        await message.answer("Трат пока нет. Напиши, например: <code>кофе 150</code>")
        return
    await message.answer("Последние траты. Нажми на строку, чтобы удалить:",
                         reply_markup=history_keyboard(rows))


@router.message(Command("export"))
async def cmd_export(message: Message):
    rows = db.all_expenses(message.from_user.id)
    if not rows:
        await message.answer("Пока нечего выгружать.")
        return
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "category", "amount", "comment"])
    for r in rows:
        writer.writerow([r["created_at"], r["category"], r["amount"], r["comment"]])
    data = buf.getvalue().encode("utf-8-sig")
    await message.answer_document(BufferedInputFile(data, filename="expenses.csv"))


# ---------- ввод трат обычным текстом ----------
@router.message(F.text & ~F.text.startswith("/"))
async def on_text(message: Message):
    uid = message.from_user.id
    now = now_local()
    lines = [ln.strip() for ln in message.text.replace(";", "\n").split("\n") if ln.strip()]
    parsed = [(ln, parse_expense(ln)) for ln in lines]
    parsed = [(ln, p) for ln, p in parsed if p]
    if not parsed:
        await message.answer("Не нашёл сумму 🤔 Напиши трату так: <code>кофе 150</code>\nСправка: /help")
        return

    saved = []
    for _, p in parsed:
        dt = now - timedelta(days=p.days_ago)
        eid = db.add_expense(uid, p.amount, p.category, p.comment, dt)
        saved.append((eid, p))

    st = budget_status(uid, now)
    tail = [status_text(st)]
    for cat in {p.category for _, p in saved}:
        warn = category_warning(uid, cat, now)
        if warn:
            tail.append(warn)

    if len(saved) == 1:
        eid, p = saved[0]
        when = "" if p.days_ago == 0 else (" (вчера)" if p.days_ago == 1 else " (позавчера)")
        head = (f"✅ <b>{fmt(p.amount)}</b> · {CATEGORY_EMOJI[p.category]} {p.category} · "
                f"{escape(p.comment)}{when}")
        if not p.known:
            head += "\n❓ Не уверен в категории, выбери ниже:"
        await message.answer(head + "\n\n" + "\n".join(tail),
                             reply_markup=expense_keyboard(eid, ask_category=not p.known))
    else:
        total = sum(p.amount for _, p in saved)
        items = "\n".join(f"• {fmt(p.amount)} · {p.category} · {escape(p.comment)}" for _, p in saved)
        await message.answer(f"✅ Записано трат: {len(saved)} на {fmt(total)}\n{items}\n\n" + "\n".join(tail))


# ---------- кнопки ----------
@router.callback_query(F.data.startswith("del:"))
async def cb_delete(call: CallbackQuery):
    expense_id = int(call.data.split(":")[1])
    ok = db.delete_expense(call.from_user.id, expense_id)
    await call.answer("Удалено" if ok else "Уже удалено")
    if call.message and ok:
        if call.message.text and call.message.text.startswith("Последние траты"):
            rows = db.last_expenses(call.from_user.id, 10)
            if rows:
                await call.message.edit_reply_markup(reply_markup=history_keyboard(rows))
            else:
                await call.message.edit_text("Трат больше нет.")
        else:
            await call.message.edit_text("↩️ Трата отменена.")


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(call: CallbackQuery):
    _, expense_id, idx = call.data.split(":")
    category = CATEGORIES[int(idx)]
    uid = call.from_user.id
    ok = db.update_category(uid, int(expense_id), category)
    await call.answer("Готово" if ok else "Трата не найдена")
    if ok and call.message:
        exp = db.get_expense(uid, int(expense_id))
        text = (f"✅ <b>{fmt(exp['amount'])}</b> · {CATEGORY_EMOJI[category]} {category} · "
                f"{escape(exp['comment'] or '')}")
        warn = category_warning(uid, category, now_local())
        if warn:
            text += "\n\n" + warn
        await call.message.edit_text(text, reply_markup=expense_keyboard(int(expense_id), ask_category=False))
