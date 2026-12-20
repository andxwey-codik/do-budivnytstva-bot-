
import os
import logging
import sqlite3
import uuid
from pathlib import Path

from telegram import (
    Update,
    ReplyKeyboardMarkup,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 5342055656
PORT = int(os.getenv("PORT", "10000"))
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "mybadbuilder")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")

DB_NAME = os.getenv("DB_PATH", "orders.db")

logging.basicConfig(level=logging.INFO)

MENU = ReplyKeyboardMarkup(
    [
        ["🛒 Оформити замовлення"],
        ["📦 Статус замовлення", "❌ Скасувати замовлення"],
        ["👷 Зв'язок з адміном"],
        ["ℹ️ Про магазин"],
    ],
    resize_keyboard=True,
)


def init_db():
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                customer_name TEXT,
                phone TEXT,
                details TEXT,
                status TEXT NOT NULL
            )
        """)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "🏗️ Вітаємо у MY BAD BUILDER!\n\n"
        "BUILD IT. BREAK IT. FIX IT.\n\n"
        "Інструменти та матеріали для будівництва.\n"
        "Обирай потрібну дію 👇",
        reply_markup=MENU,
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    user = update.effective_user
    text = message.text.strip()
    step = context.user_data.get("step")

    if text == "🛒 Оформити замовлення":
        context.user_data.clear()
        context.user_data["step"] = "name"
        await message.reply_text("Напиши своє ім'я:")
        return

    if text == "📦 Статус замовлення":
        context.user_data["step"] = "status"
        await message.reply_text("Введи номер замовлення:")
        return

    if text == "❌ Скасувати замовлення":
        context.user_data["step"] = "cancel"
        await message.reply_text("Введи номер замовлення для скасування:")
        return

    if text == "👷 Зв'язок з адміном":
        context.user_data["step"] = "contact"
        await message.reply_text("Напиши повідомлення адміністратору:")
        return

    if text == "ℹ️ Про магазин":
        await message.reply_text(
            "🏗️ MY BAD BUILDER\nBUILD IT. BREAK IT. FIX IT.",
            reply_markup=MENU,
        )
        return

    if step == "name":
        context.user_data["name"] = text
        context.user_data["step"] = "phone"
        await message.reply_text("Введи номер телефону:")
        return

    if step == "phone":
        context.user_data["phone"] = text
        context.user_data["step"] = "details"
        await message.reply_text(
            "Напиши товари, кількість і місто доставки:"
        )
        return

    if step == "details":
        order_id = uuid.uuid4().hex[:8].upper()
        name = context.user_data["name"]
        phone = context.user_data["phone"]

        with sqlite3.connect(DB_NAME) as conn:
            conn.execute(
                """INSERT INTO orders
                VALUES (?, ?, ?, ?, ?, ?)""",
                (order_id, user.id, name, phone, text, "Очікує підтвердження"),
            )

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Підтвердити", callback_data=f"confirm:{order_id}"),
            InlineKeyboardButton("❌ Відхилити", callback_data=f"reject:{order_id}"),
        ]])

        await context.bot.send_message(
            ADMIN_ID,
            f"🛒 НОВЕ ЗАМОВЛЕННЯ #{order_id}\n\n"
            f"👤 {name}\n📱 {phone}\n"
            f"🆔 {user.id}\n\n📦 {text}",
            reply_markup=keyboard,
        )

        context.user_data.clear()
        await message.reply_text(
            f"✅ Замовлення #{order_id} прийнято!\nОчікуй підтвердження.",
            reply_markup=MENU,
        )
        return

    if step == "status":
        order_id = text.upper().replace("#", "")
        with sqlite3.connect(DB_NAME) as conn:
            result = conn.execute(
                "SELECT user_id, status FROM orders WHERE order_id=?",
                (order_id,),
            ).fetchone()

        context.user_data.clear()
        if result and result[0] == user.id:
            await message.reply_text(
                f"📦 #{order_id}\nСтатус: {result[1]}",
                reply_markup=MENU,
            )
        else:
            await message.reply_text("Замовлення не знайдено.", reply_markup=MENU)
        return

    if step == "cancel":
        order_id = text.upper().replace("#", "")
        with sqlite3.connect(DB_NAME) as conn:
            result = conn.execute(
                "SELECT user_id FROM orders WHERE order_id=?",
                (order_id,),
            ).fetchone()

            if result and result[0] == user.id:
                conn.execute(
                    "UPDATE orders SET status=? WHERE order_id=?",
                    ("Запит на скасування", order_id),
                )

        context.user_data.clear()
        if result and result[0] == user.id:
            await context.bot.send_message(
                ADMIN_ID,
                f"❌ Запит на скасування #{order_id}\nПокупець: {user.full_name}",
            )
            await message.reply_text("Запит передано адміністратору.", reply_markup=MENU)
        else:
            await message.reply_text("Замовлення не знайдено.", reply_markup=MENU)
        return

    if step == "contact":
        context.user_data.clear()
        await context.bot.send_message(
            ADMIN_ID,
            f"👷 Повідомлення від {user.full_name}\n"
            f"ID: {user.id}\n\n{text}",
        )
        await message.reply_text("✅ Повідомлення передано!", reply_markup=MENU)
        return

    await message.reply_text("Обери дію в меню 👇", reply_markup=MENU)


async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if query.from_user.id != ADMIN_ID:
        await query.answer("Недоступно.")
        return

    await query.answer()
    action, order_id = query.data.split(":", 1)

    with sqlite3.connect(DB_NAME) as conn:
        result = conn.execute(
            "SELECT user_id FROM orders WHERE order_id=?",
            (order_id,),
        ).fetchone()

        if not result:
            await query.edit_message_text("Замовлення не знайдено.")
            return

        status = "Підтверджено" if action == "confirm" else "Відхилено"
        conn.execute(
            "UPDATE orders SET status=? WHERE order_id=?",
            (status, order_id),
        )

    await context.bot.send_message(
        result[0],
        f"Замовлення #{order_id}: {status}",
    )
    await query.edit_message_text(f"#{order_id}\nСтатус: {status}")


async def health(request):
    from aiohttp import web
    return web.Response(text="MY BAD BUILDER bot is running!")


def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не заданий!")

    if not WEBHOOK_URL:
        raise RuntimeError("WEBHOOK_URL не заданий!")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(admin_action))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=WEBHOOK_PATH,
        webhook_url=f"{WEBHOOK_URL.rstrip('/')}/{WEBHOOK_PATH}",
    )


if __name__ == "__main__":
    main()
