"""Расчёты: остаток бюджета, безопасный лимит на день, прогноз, отчёты и графики."""
import io
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from . import db
from .config import CATEGORY_EMOJI, TIMEZONE


def now_local() -> datetime:
    """Текущее время в часовом поясе пользователя (без tzinfo)."""
    return datetime.now(ZoneInfo(TIMEZONE)).replace(tzinfo=None)


def fmt(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ") + " ₽"


# ---------- границы периодов ----------
def day_range(now):
    start = datetime(now.year, now.month, now.day)
    return start, start + timedelta(days=1)


def week_range(now):
    """Последние 7 дней, включая сегодня."""
    _, end = day_range(now)
    return end - timedelta(days=7), end


def month_range(now):
    start = datetime(now.year, now.month, 1)
    return start, start + timedelta(days=monthrange(now.year, now.month)[1])


def prev_range(period: str, start, end):
    if period == "month":
        prev_end = start
        prev_start = (start - timedelta(days=1)).replace(day=1)
        return prev_start, prev_end
    delta = end - start
    return start - delta, start


# ---------- статус бюджета ----------
@dataclass
class Status:
    budget: float
    spent_month: float
    spent_today: float
    remaining: float
    days_left: int          # включая сегодня
    daily_limit: float      # безопасный лимит на день
    left_today: float       # сколько ещё можно потратить сегодня
    runs_out_day: int       # прогноз: день месяца, когда закончатся деньги (0 = хватит)
    exceeded: bool


def budget_status(user_id: int, now: datetime):
    budget = db.get_budget(user_id)
    if not budget:
        return None
    m_start, m_end = month_range(now)
    d_start, d_end = day_range(now)
    spent_month = db.sum_between(user_id, m_start, m_end)
    spent_today = db.sum_between(user_id, d_start, d_end)
    days_in_month = (m_end - m_start).days
    days_left = days_in_month - now.day + 1

    spent_before_today = spent_month - spent_today
    daily_limit = max(budget - spent_before_today, 0) / days_left
    left_today = daily_limit - spent_today

    runs_out = 0
    if now.day >= 3 and spent_month > 0:
        avg = spent_month / now.day
        if avg * days_in_month > budget:
            runs_out = min(max(int(budget / avg), now.day), days_in_month)

    return Status(budget=budget, spent_month=spent_month, spent_today=spent_today,
                  remaining=budget - spent_month, days_left=days_left, daily_limit=daily_limit,
                  left_today=left_today, runs_out_day=runs_out, exceeded=spent_month >= budget)


def status_text(st) -> str:
    if st is None:
        return "💡 Задай месячный бюджет командой /budget 30000, и я буду считать безопасный лимит на день."
    lines = []
    if st.left_today >= 0:
        lines.append(f"📅 На сегодня осталось ≈ <b>{fmt(st.left_today)}</b> (лимит на день ≈ {fmt(st.daily_limit)})")
    else:
        lines.append(f"📅 Дневной лимит ({fmt(st.daily_limit)}) превышен на <b>{fmt(-st.left_today)}</b>")
    if st.exceeded:
        lines.append(f"🚨 Месячный бюджет исчерпан: потрачено {fmt(st.spent_month)} из {fmt(st.budget)}")
    else:
        lines.append(f"💰 Остаток бюджета: <b>{fmt(st.remaining)}</b> из {fmt(st.budget)} (дней до конца месяца: {st.days_left})")
        if st.runs_out_day:
            lines.append(f"⚠️ При текущем темпе денег хватит примерно до {st.runs_out_day}-го числа")
    return "\n".join(lines)


def category_warning(user_id: int, category: str, now: datetime):
    limit = db.get_limits(user_id).get(category)
    if not limit:
        return None
    start, end = month_range(now)
    spent = db.sum_between(user_id, start, end, category)
    pct = spent / limit * 100
    if pct >= 100:
        return f"🚨 Лимит по категории «{category}» превышен: {fmt(spent)} из {fmt(limit)}"
    if pct >= 80:
        return f"⚠️ По категории «{category}» потрачено {pct:.0f}% лимита ({fmt(spent)} из {fmt(limit)})"
    return None


# ---------- отчёты ----------
PERIOD_TITLES = {"today": "сегодня", "week": "последние 7 дней", "month": "этот месяц"}


def _range(period, now):
    return {"today": day_range, "week": week_range, "month": month_range}[period](now)


def build_report(user_id: int, period: str, now: datetime):
    """Возвращает (текст, png-байты графика или None)."""
    start, end = _range(period, now)
    rows = db.expenses_between(user_id, start, end)
    title = PERIOD_TITLES[period]
    if not rows:
        return f"За период «{title}» трат пока нет.", None

    total = sum(r["amount"] for r in rows)
    by_cat = defaultdict(float)
    for r in rows:
        by_cat[r["category"]] += r["amount"]
    ordered = sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)

    lines = [f"📊 <b>Расходы: {title}</b>", f"Всего: <b>{fmt(total)}</b>", ""]
    for cat, val in ordered:
        lines.append(f"{CATEGORY_EMOJI.get(cat, '•')} {cat}: {fmt(val)} ({val / total * 100:.0f}%)")

    if period != "today":
        p_start, p_end = prev_range(period, start, end)
        prev_total = db.sum_between(user_id, p_start, p_end)
        label = "прошлого месяца" if period == "month" else "предыдущих 7 дней"
        if prev_total > 0:
            diff = (total - prev_total) / prev_total * 100
            lines += ["", f"Для сравнения, траты {label}: {fmt(prev_total)} ({diff:+.0f}%)"]
        days = max((min(now, end) - start).days + 1, 1) if period == "month" else 7
        lines.append(f"В среднем в день: {fmt(total / days)}")

    st = budget_status(user_id, now) if period == "month" else None
    if st:
        lines += ["", status_text(st)]

    chart = None if period == "today" else _chart(rows, ordered, period, start, end, title)
    return "\n".join(lines), chart


def _chart(rows, ordered, period, start, end, title) -> bytes:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw={"width_ratios": [1, 1.3]})
    cats = [c for c, _ in ordered][::-1]
    vals = [v for _, v in ordered][::-1]
    ax1.barh(cats, vals, color="#4c78a8")
    ax1.set_title("По категориям, ₽")

    days = [start + timedelta(days=i) for i in range((end - start).days)]
    per_day = defaultdict(float)
    for r in rows:
        per_day[r["created_at"][:10]] += r["amount"]
    ys = [per_day.get(d.strftime("%Y-%m-%d"), 0) for d in days]
    labels = [d.strftime("%d") if period == "month" else d.strftime("%d.%m") for d in days]
    ax2.bar(range(len(days)), ys, color="#f58518")
    step = 2 if len(days) > 15 else 1
    ax2.set_xticks(range(0, len(days), step))
    ax2.set_xticklabels(labels[::step], fontsize=8)
    ax2.set_title("По дням, ₽")

    for ax in (ax1, ax2):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x" if ax is ax1 else "y", alpha=0.3)
    fig.suptitle(f"Расходы: {title}")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    plt.close(fig)
    return buf.getvalue()
