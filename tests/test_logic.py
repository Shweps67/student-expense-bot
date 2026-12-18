"""Тесты логики бота: python -m pytest -q"""
import os
import sys
from datetime import datetime

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import db, stats                       # noqa: E402
from bot.parser import parse_expense            # noqa: E402


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()


# ---------- парсер ----------
@pytest.mark.parametrize("text, amount, category, known", [
    ("кофе 150", 150, "еда", True),
    ("150 кофе", 150, "еда", True),
    ("такси 320р", 320, "транспорт", True),
    ("обед 300 еда", 300, "еда", True),
    ("кино 1.5к", 1500, "развлечения", True),
    ("аренда 12 000", 12000, "жильё", True),
    ("подарок 700", 700, "прочее", False),
    ("500", 500, "прочее", False),
    ("лекарства 450,50", 450.5, "здоровье", True),
])
def test_parse(text, amount, category, known):
    p = parse_expense(text)
    assert p.amount == amount
    assert p.category == category
    assert p.known == known


def test_parse_no_amount():
    assert parse_expense("привет") is None
    assert parse_expense("кофе без суммы") is None


def test_parse_yesterday_and_comment():
    p = parse_expense("вчера обед 280")
    assert p.days_ago == 1 and p.category == "еда" and p.comment == "обед"


def test_k_suffix_not_confused_with_word():
    p = parse_expense("150 книга")
    assert p.amount == 150 and p.category == "учёба"


# ---------- бюджет и лимит на день ----------
NOW = datetime(2026, 10, 10, 14, 0)  # 10 октября, 31 день в месяце


def test_budget_status_basic():
    db.set_budget(1, 31000)
    db.add_expense(1, 5000, "еда", "продукты", datetime(2026, 10, 3, 12))
    db.add_expense(1, 400, "еда", "обед", datetime(2026, 10, 10, 13))
    st = stats.budget_status(1, NOW)
    assert st.spent_month == 5400
    assert st.days_left == 22                    # 31 - 10 + 1
    assert st.daily_limit == pytest.approx((31000 - 5000) / 22)
    assert st.left_today == pytest.approx(st.daily_limit - 400)
    assert st.remaining == 25600
    assert not st.exceeded


def test_forecast_runs_out():
    db.set_budget(1, 10000)
    db.add_expense(1, 6000, "еда", "много", datetime(2026, 10, 2, 12))
    st = stats.budget_status(1, NOW)             # 600 в день -> 10000 хватит на ~16 дней
    assert st.runs_out_day == 16


def test_no_forecast_when_enough():
    db.set_budget(1, 100000)
    db.add_expense(1, 1000, "еда", "x", datetime(2026, 10, 2, 12))
    assert stats.budget_status(1, NOW).runs_out_day == 0


def test_exceeded_and_no_budget():
    assert stats.budget_status(5, NOW) is None
    db.set_budget(2, 1000)
    db.add_expense(2, 1500, "еда", "x", datetime(2026, 10, 5, 12))
    st = stats.budget_status(2, NOW)
    assert st.exceeded and st.daily_limit == 0


def test_users_are_isolated():
    db.add_expense(1, 100, "еда", "a", NOW)
    db.add_expense(2, 900, "еда", "b", NOW)
    s, e = stats.month_range(NOW)
    assert db.sum_between(1, s, e) == 100


# ---------- лимиты по категориям ----------
def test_category_warning():
    db.set_limit(1, "еда", 1000)
    db.add_expense(1, 850, "еда", "x", datetime(2026, 10, 5, 12))
    assert "85%" in stats.category_warning(1, "еда", NOW)
    db.add_expense(1, 300, "еда", "y", datetime(2026, 10, 6, 12))
    assert "превышен" in stats.category_warning(1, "еда", NOW)
    assert stats.category_warning(1, "транспорт", NOW) is None


# ---------- отчёты ----------
def test_report_empty_and_full():
    text, chart = stats.build_report(1, "week", NOW)
    assert "нет" in text and chart is None
    db.add_expense(1, 300, "еда", "обед", datetime(2026, 10, 9, 12))
    db.add_expense(1, 100, "транспорт", "метро", datetime(2026, 10, 10, 9))
    text, chart = stats.build_report(1, "week", NOW)
    assert "400" in text and chart[:4] == b"\x89PNG"
    text, chart = stats.build_report(1, "month", NOW)
    assert chart is not None


def test_week_range_includes_today():
    s, e = stats.week_range(NOW)
    assert s == datetime(2026, 10, 4) and e == datetime(2026, 10, 11)
