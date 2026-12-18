"""Настройки бота. Токен берётся из файла .env (в репозиторий он не попадает)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
# Часовой пояс для определения «сегодня» и «в этом месяце»
TIMEZONE = os.getenv("TIMEZONE", "Asia/Yekaterinburg")
DB_PATH = os.getenv("DB_PATH", str(ROOT / "expenses.db"))

CATEGORIES = ["еда", "транспорт", "жильё", "развлечения", "учёба",
              "здоровье", "одежда", "подписки", "прочее"]
CATEGORY_EMOJI = {"еда": "🍔", "транспорт": "🚌", "жильё": "🏠", "развлечения": "🎮",
                  "учёба": "📚", "здоровье": "💊", "одежда": "👕", "подписки": "📺",
                  "прочее": "📦"}
