"""Телеграм-бот-переводчик на вымышленный язык.

Запуск:  python bot.py
Токен берётся из переменной окружения BOT_TOKEN или из файла .env
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import (
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.filters import Command
from aiogram.types import Message

from translator import split_direction, translate_message

TELEGRAM_LIMIT = 4096

HELP_TEXT = (
    "Я перевожу между русским и вымышленным языком.\n\n"
    "• Русский → вымышленный: просто пришли текст.\n"
    "• Вымышленный → русский: поставь в начале текста маркер — «с42б»,\n"
    "  «с45б», «с42п», «с42бимх», «с42пимх» или «мх».\n\n"
    "Пример:\n"
    "привет! как дела?\n"
    "→ с42б приветтсц кц! как деласц кц?\n\n"
    "Если абзацев несколько — в конце каждого «вф», а в самом конце «ХжХ».\n"
    "Начало текста на вымышленном зависит от первой буквы:\n"
    "согласная → «с42б», гласная → «мх».\n"
    "После имён и слов вроде «мама», «брат», «друг» вместо «сц» ставится «РР».\n"
    "Такой текст можно просто прислать обратно — я переведу его на русский."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("translator-bot")


def load_token() -> str:
    token = os.getenv("BOT_TOKEN", "").strip()
    if token:
        return token
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() == "BOT_TOKEN":
                    return value.strip().strip("'\"")
    raise SystemExit("Не найден BOT_TOKEN (переменная окружения или .env)")


def split_chunks(text: str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    """Режет длинный текст на куски по лимиту Телеграма, по возможности по строкам."""
    chunks: list[str] = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text:
        chunks.append(text)
    return chunks


dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(HELP_TEXT)


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT)


@dp.message(F.text)
async def on_text(message: Message) -> None:
    text = message.text or ""
    reverse, body = split_direction(text)

    if reverse and not body.strip():
        await message.reply("После «с42б» нужен текст для перевода.")
        return

    try:
        result = translate_message(text)
    except Exception:
        log.exception("Ошибка перевода")
        await message.reply("Не получилось перевести этот текст.")
        return

    if not result.strip():
        await message.reply("Пустой текст — переводить нечего.")
        return

    for chunk in split_chunks(result):
        await message.reply(chunk)


@dp.message()
async def on_other(message: Message) -> None:
    await message.reply("Я работаю только с текстом 🙂")


async def wait_for_telegram(bot: Bot, attempts: int = 12, delay: float = 5.0) -> None:
    """Ждёт Telegram при старте: сеть/VPN могут быть доступны не сразу."""
    for attempt in range(1, attempts + 1):
        try:
            me = await bot.get_me()
            log.info("Запущен бот @%s", me.username)
            return
        except TelegramUnauthorizedError as exc:
            raise SystemExit("Telegram отклонил токен из .env") from exc
        except TelegramRetryAfter as exc:
            wait = max(delay, float(exc.retry_after) + 1.0)
            log.warning("Telegram flood control (попытка %d/%d), ждём %.0f с", attempt, attempts, wait)
            await asyncio.sleep(wait)
        except TelegramNetworkError as exc:
            if attempt == attempts:
                raise
            log.warning(
                "Telegram недоступен (попытка %d/%d): %s — повтор через %.0f с",
                attempt, attempts, exc, delay,
            )
            await asyncio.sleep(delay)


async def main() -> None:
    bot = Bot(load_token())
    await wait_for_telegram(bot)
    log.info("Polling запущен")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
