
import os
import sqlite3
import logging
import uuid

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
DB_NAME = "orders.db"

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


def db():
    return sqlite3.connect(DB_NAME)


def init_db():
    with db() as conn:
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
        "Обирай потрібну дію нижче 👇",
        reply_markup=MENU,
    )


async def begin_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["step"] = "name"
    await update.message.reply_text(
        "🛒 Оформлення замовлення\n\n"
        "Напиши своє ім'я:"
    )


async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["step"] = "status"
    await update.message.reply_text(
        "📦 Введи номер свого замовлення:"
    )


async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["step"] = "cancel"
    await update.message.reply_text(
        "❌ Введи номер замовлення, яке хочеш скасувати:"
    )


async def contact_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["step"] = "contact"
    await update.message.reply_text(
        "👷 Напиши своє повідомлення адміністратору:"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    user = update.effective_user
    text = message.text.strip()
    step = context.user_data.get("step")

    if text == "🛒 Оформити замовлення":
        await begin_order(update, context)
        return

    if text == "📦 Статус замовлення":
        await show_status(update, context)
        return

    if text == "❌ Скасувати замовлення":
        await cancel_order(update, context)
        return

    if text == "👷 Зв'язок з адміном":
        await contact_admin(update, context)
        return

    if text == "ℹ️ Про магазин":
        await message.reply_text(
            "🏗️ MY BAD BUILDER\n"
            "BUILD IT. BREAK IT. FIX IT.\n\n"
            "Магазин інструментів і будівельних матеріалів.",
            reply_markup=MENU,
        )
        return

    if step == "name":
        context.user_data["customer_name"] = text
        context.user_data["step"] = "phone"
        await message.reply_text("📱 Тепер введи свій номер телефону:")
        return

    if step == "phone":
        context.user_data["phone"] = text
        context.user_data["step"] = "details"
        await message.reply_text(
            "🧰 Напиши, які товари хочеш замовити, "
            "їхню кількість та місто доставки:"
        )
        return

    if step == "details":
        order_id = uuid.uuid4().hex[:8].upper()
        name = context.user_data.get("customer_name", "")
        phone = context.user_data.get("phone", "")

        with db() as conn:
            conn.execute(
                """INSERT INTO orders
                (order_id, user_id, customer_name, phone, details, status)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (order_id, user.id, name, phone, text, "Очікує підтвердження"),
            )

        admin_keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "✅ Підтвердити",
                    callback_data=f"confirm:{order_id}"
                ),
                InlineKeyboardButton(
                    "❌ Відхилити",
                    callback_data=f"reject:{order_id}"
                ),
            ]
        ])

        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"🛒 НОВЕ ЗАМОВЛЕННЯ #{order_id}\n\n"
                f"👤 Покупець: {name}\n"
                f"📱 Телефон: {phone}\n"
                f"🆔 Telegram ID: {user.id}\n\n"
                f"📦 Замовлення:\n{text}\n\n"
                f"Статус: очікує підтвердження"
            ),
            reply_markup=admin_keyboard,
        )

        context.user_data.clear()

        await message.reply_text(
            f"✅ Замовлення прийнято!\n\n"
            f"Твій номер: #{order_id}\n"
            f"Очікуй підтвердження від виконроба.",
            reply_markup=MENU,
        )
        return

    if step == "status":
        with db() as conn:
            result = conn.execute(
                "SELECT user_id, status FROM orders WHERE order_id = ?",
                (text.upper().replace("#", ""),),
            ).fetchone()

        context.user_data.clear()

        if result and result[0] == user.id:
            await message.reply_text(
                f"📦 Замовлення #{text.upper().replace('#', '')}\n\n"
                f"Статус: {result[1]}",
                reply_markup=MENU,
            )
        else:
            await message.reply_text(
                "Не знайшов замовлення з таким номером.",
                reply_markup=MENU,
            )
        return

    if step == "cancel":
        order_id = text.upper().replace("#", "")

        with db() as conn:
            result = conn.execute(
                "SELECT user_id, status FROM orders WHERE order_id = ?",
                (order_id,),
            ).fetchone()

            if result and result[0] == user.id:
                conn.execute(
                    "UPDATE orders SET status = ? WHERE order_id = ?",
                    ("Запит на скасування", order_id),
                )

        context.user_data.clear()

        if result and result[0] == user.id:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=f"❌ Запит на скасування замовлення #{order_id}\n"
                     f"Покупець: {user.full_name}\n"
                     f"Telegram ID: {user.id}",
            )
            await message.reply_text(
                "Запит на скасування передано адміністратору.",
                reply_markup=MENU,
            )
        else:
            await message.reply_text(
                "Замовлення не знайдено.",
                reply_markup=MENU,
            )
        return

    if step == "contact":
        context.user_data.clear()

        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"👷 Повідомлення від покупця\n\n"
                f"Ім'я: {user.full_name}\n"
                f"Username: @{user.username or 'немає'}\n"
                f"ID: {user.id}\n\n"
                f"{text}"
            ),
        )

        await message.reply_text(
            "✅ Повідомлення передано адміністратору!",
            reply_markup=MENU,
        )
        return

    await message.reply_text(
        "Обери потрібну дію в меню 👇",
        reply_markup=MENU,
    )


async def admin_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.from_user.id != ADMIN_ID:
        await query.answer("Ця кнопка доступна лише адміністратору.")
        return

    action, order_id = query.data.split(":", 1)

    with db() as conn:
        result = conn.execute(
            "SELECT user_id FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()

        if not result:
            await query.edit_message_text("Замовлення не знайдено.")
            return

        customer_id = result[0]

        if action == "confirm":
            status = "Підтверджено"
            customer_message = (
                f"✅ Твоє замовлення #{order_id} підтверджено!\n"
                "Виконроб зв'яжеться з тобою."
            )
        else:
            status = "Відхилено"
            customer_message = (
                f"❌ Замовлення #{order_id} відхилено.\n"
                "Зв'яжись з адміністратором, якщо маєш питання."
            )

        conn.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?",
            (status, order_id),
        )

    await context.bot.send_message(
        chat_id=customer_id,
        text=customer_message,
    )

    await query.edit_message_text(
        f"Замовлення #{order_id}\nСтатус: {status}"
    )


async def confirm_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    if not context.args:
        await update.message.reply_text(
            "Використання: /confirm_order НОМЕР"
        )
        return

    order_id = context.args[0].upper().replace("#", "")

    with db() as conn:
        result = conn.execute(
            "SELECT user_id FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()

        if not result:
            await update.message.reply_text("Замовлення не знайдено.")
            return

        conn.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?",
            ("Підтверджено", order_id),
        )

    await context.bot.send_message(
        chat_id=result[0],
        text=f"✅ Замовлення #{order_id} підтверджено!",
    )
    await update.message.reply_text("Замовлення підтверджено.")


def main():
    if not BOT_TOKEN:
        raise RuntimeError("У Render не задано BOT_TOKEN!")

    init_db()

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", show_status))
    app.add_handler(CommandHandler("cancel_order", cancel_order))
    app.add_handler(CommandHandler("contact", contact_admin))
    app.add_handler(CommandHandler("confirm_order", confirm_command))

    app.add_handler(CallbackQueryHandler(admin_action))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )

    print("MY BAD BUILDER is running!")
    app.run_polling()


if __name__ == "__main__":
    main()
