from __future__ import annotations

import asyncio
import aiohttp
import random
import time
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("stress_bot")

from config import *

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# ========================= СТАТИСТИКА =========================

stats = {
    "total_requests": 0,
    "success": 0,
    "failed": 0,
    "active_users": 0,
}

# ========================= ГЛАВНОЕ МЕНЮ =========================

@dp.message(Command("start"))
async def start(message: Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 ЗАПУСТИТЬ МАКСИМАЛЬНУЮ НАГРУЗКУ", callback_data="start_max")
    kb.button(text="📊 СТАТИСТИКА", callback_data="stats")
    kb.button(text="🛑 ОСТАНОВИТЬ", callback_data="stop")
    kb.adjust(1)

    await message.answer(
        "🔥 <b>СТРЕСС-ТЕСТ БОТ</b>\n\n"
        "⚡ Отправляет максимальное количество запросов.\n"
        "🛑 Остановить в любой момент.\n\n"
        "⚠️ <b>ВНИМАНИЕ:</b>\n"
        "Используйте только для своих целей.",
        reply_markup=kb.as_markup()
    )

# ========================= МАКСИМАЛЬНАЯ НАГРУЗКА =========================

running_tests = {}

async def stress_test(url: str, message: Message):
    """Максимальная нагрузка — запросы на пределе"""
    global stats

    test_id = f"{message.from_user.id}_{int(time.time())}"
    running_tests[test_id] = True

    threads = MAX_THREADS
    total = MAX_REQUESTS

    success = 0
    failed = 0
    start_time = time.time()

    await message.edit_text(
        f"⚡ <b>СТРЕСС-ТЕСТ ЗАПУЩЕН!</b>\n\n"
        f"📍 <b>Цель:</b> {url}\n"
        f"🧵 <b>Потоков:</b> {threads}\n"
        f"📊 <b>Запросов:</b> {total}\n\n"
        f"⏳ Начинаю..."
    )

    semaphore = asyncio.Semaphore(threads)

    async def worker():
        nonlocal success, failed
        if not running_tests.get(test_id, False):
            return

        async with semaphore:
            try:
                async with aiohttp.ClientSession() as session:
                    start_req = time.time()
                    async with session.get(url, timeout=TIMEOUT) as resp:
                        elapsed = time.time() - start_req
                        if resp.status < 400:
                            success += 1
                        else:
                            failed += 1
            except:
                failed += 1

    tasks = []
    for i in range(total):
        if not running_tests.get(test_id, False):
            break
        tasks.append(asyncio.create_task(worker()))
        if i % 100 == 0:
            try:
                elapsed = time.time() - start_time
                rps = (success + failed) / elapsed if elapsed > 0 else 0
                await message.edit_text(
                    f"⚡ <b>ИДЁТ НАГРУЗКА...</b>\n\n"
                    f"📍 <b>Цель:</b> {url}\n"
                    f"✅ <b>Успешно:</b> {success}\n"
                    f"❌ <b>Ошибок:</b> {failed}\n"
                    f"⚡ <b>RPS:</b> {rps:.0f}\n"
                    f"⏳ <b>Прогресс:</b> {(success + failed) / total * 100:.1f}%"
                )
            except:
                pass

    await asyncio.gather(*tasks, return_exceptions=True)

    elapsed = time.time() - start_time
    rps = (success + failed) / elapsed if elapsed > 0 else 0

    stats["total_requests"] += success + failed
    stats["success"] += success
    stats["failed"] += failed

    running_tests.pop(test_id, None)

    text = "🔥 <b>ТЕСТ ЗАВЕРШЁН!</b>\n\n"
    text += f"📍 <b>Цель:</b> {url}\n"
    text += f"⏱ <b>Время:</b> {elapsed:.2f}с\n"
    text += f"✅ <b>Успешно:</b> {success}\n"
    text += f"❌ <b>Ошибок:</b> {failed}\n"
    text += f"📊 <b>Всего:</b> {success + failed}\n"
    text += f"⚡ <b>RPS:</b> {rps:.0f}\n"

    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 ПОВТОРИТЬ", callback_data=f"retest_{url}")
    kb.button(text="🏠 МЕНЮ", callback_data="menu")
    kb.adjust(1)

    await message.edit_text(text, reply_markup=kb.as_markup())

# ========================= КОМАНДЫ =========================

@dp.callback_query(F.data == "start_max")
async def start_max(callback: CallbackQuery):
    await callback.message.edit_text(
        "🌐 <b>ВВЕДИТЕ URL</b>\n\n"
        "Пример: <code>https://example.com</code>"
    )
    await callback.answer()

@dp.message()
async def handle_url(message: Message):
    url = message.text.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    if not url or "." not in url:
        await message.answer("❌ Неверный URL. Попробуйте снова.")
        return

    loading = await message.answer("⚡ Запускаю стресс-тест...")
    await stress_test(url, loading)

@dp.callback_query(F.data.startswith("retest_"))
async def retest(callback: CallbackQuery):
    url = callback.data.replace("retest_", "")
    await callback.answer()
    loading = await callback.message.answer("⚡ Запускаю стресс-тест...")
    await stress_test(url, loading)

@dp.callback_query(F.data == "stop")
async def stop(callback: CallbackQuery):
    global running_tests
    running_tests = {}
    await callback.message.edit_text("🛑 <b>ВСЕ ТЕСТЫ ОСТАНОВЛЕНЫ</b>")
    await callback.answer()

@dp.callback_query(F.data == "stats")
async def show_stats(callback: CallbackQuery):
    text = "📊 <b>СТАТИСТИКА</b>\n\n"
    text += f"📊 Всего запросов: {stats['total_requests']}\n"
    text += f"✅ Успешно: {stats['success']}\n"
    text += f"❌ Ошибок: {stats['failed']}\n"

    kb = InlineKeyboardBuilder()
    kb.button(text="◀️ НАЗАД", callback_data="menu")
    await callback.message.edit_text(text, reply_markup=kb.as_markup())
    await callback.answer()

@dp.callback_query(F.data == "menu")
async def menu(callback: CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="🚀 ЗАПУСТИТЬ МАКСИМАЛЬНУЮ НАГРУЗКУ", callback_data="start_max")
    kb.button(text="📊 СТАТИСТИКА", callback_data="stats")
    kb.button(text="🛑 ОСТАНОВИТЬ", callback_data="stop")
    kb.adjust(1)

    await callback.message.edit_text(
        "🔥 <b>СТРЕСС-ТЕСТ БОТ</b>\n\n"
        "⚡ Отправляет максимальное количество запросов.\n"
        "🛑 Остановить в любой момент.",
        reply_markup=kb.as_markup()
    )
    await callback.answer()

# ========================= ЗАПУСК =========================

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("🛑 Бот остановлен")
