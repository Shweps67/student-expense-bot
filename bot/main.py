"""Запуск бота: python -m bot.main"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

from . import db
from .config import BOT_TOKEN
from .handlers import router


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Не задан BOT_TOKEN. Создай файл .env по образцу .env.example")
    logging.basicConfig(level=logging.INFO)
    db.init_db()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="left", description="Сколько осталось и лимит на день"),
        BotCommand(command="today", description="Траты за сегодня"),
        BotCommand(command="week", description="Отчёт за 7 дней"),
        BotCommand(command="month", description="Отчёт за месяц"),
        BotCommand(command="budget", description="Задать месячный бюджет"),
        BotCommand(command="limit", description="Лимит на категорию"),
        BotCommand(command="history", description="Последние траты"),
        BotCommand(command="export", description="Выгрузить траты в CSV"),
        BotCommand(command="help", description="Справка"),
    ])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
