
import os
import logging
import psycopg

from psycopg.rows import dict_row
from telegram import (
    Update, ReplyKeyboardMarkup,
    InlineKeyboardButton, InlineKeyboardMarkup
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

TOKEN = os.environ["BOT_TOKEN"]
DATABASE_URL = os.environ["DATABASE_URL"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)

CATEGORIES = [
    "Автомобили", "Телефоны и техника", "Мебель",
    "Недвижимость", "Одежда", "Услуги", "Работа", "Другое"
]

REGIONS = ["Чеченская Республика", "Республика Ингушетия"]

CITIES = {
    "Чеченская Республика": [
        "Грозный", "Аргун", "Гудермес", "Шали",
        "Урус-Мартан", "Ачхой-Мартан", "Другой"
    ],
    "Республика Ингушетия": [
        "Назрань", "Магас", "Малгобек", "Карабулак",
        "Сунжа", "Другой"
    ]
}


def db():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS listings (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                price BIGINT NOT NULL,
                region TEXT NOT NULL,
                city TEXT NOT NULL,
                category TEXT NOT NULL,
                photo TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def keyboard(items):
    return ReplyKeyboardMarkup(
        [[x] for x in items],
        resize_keyboard=True
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "🛍 Добро пожаловать в Купи Продай 9506!\n\n"
        "Площадка объявлений Чечни и Ингушетии.",
        reply_markup=keyboard([
            "➕ Подать объявление",
            "🔎 Найти объявление",
            "📋 Мои объявления"
        ])
    )


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""
    state = context.user_data.get("state")

    if text == "➕ Подать объявление":
        context.user_data.clear()
        context.user_data["state"] = "region"
        await update.message.reply_text(
            "Выбери регион:",
            reply_markup=keyboard(REGIONS)
        )
        return

    if text == "🔎 Найти объявление":
        context.user_data.clear()
        context.user_data["state"] = "search"
        await update.message.reply_text(
            "Выбери регион:",
            reply_markup=keyboard(["Все регионы"] + REGIONS)
        )
        return

    if text == "📋 Мои объявления":
        with db() as conn:
            rows = conn.execute(
                "SELECT id, title, price, status FROM listings "
                "WHERE user_id=%s ORDER BY id DESC LIMIT 15",
                (update.effective_user.id,)
            ).fetchall()

        if not rows:
            await update.message.reply_text("У тебя пока нет объявлений.")
            return

        for row in rows:
            await update.message.reply_text(
                f"#{row['id']} {row['title']}\n"
                f"Цена: {row['price']} ₽\n"
                f"Статус: {row['status']}"
            )
        return

    if state == "region":
        if text not in REGIONS:
            await update.message.reply_text("Выбери регион кнопкой.")
            return
        context.user_data["region"] = text
        context.user_data["state"] = "city"
        await update.message.reply_text(
            "Выбери город:",
            reply_markup=keyboard(CITIES[text])
        )
        return

    if state == "city":
        if text not in CITIES[context.user_data["region"]]:
            await update.message.reply_text("Выбери город кнопкой.")
            return
        context.user_data["city"] = text
        context.user_data["state"] = "category"
        await update.message.reply_text(
            "Выбери категорию:",
            reply_markup=keyboard(CATEGORIES)
        )
        return

    if state == "category":
        if text not in CATEGORIES:
            await update.message.reply_text("Выбери категорию кнопкой.")
            return
        context.user_data["category"] = text
        context.user_data["state"] = "title"
        await update.message.reply_text("Напиши название товара:")
        return

    if state == "title":
        if len(text) < 3 or len(text) > 100:
            await update.message.reply_text("Название должно содержать от 3 до 100 символов.")
            return
        context.user_data["title"] = text
        context.user_data["state"] = "description"
        await update.message.reply_text("Напиши описание товара:")
        return

    if state == "description":
        if len(text) < 5 or len(text) > 1500:
            await update.message.reply_text("Описание: от 5 до 1500 символов.")
            return
        context.user_data["description"] = text
        context.user_data["state"] = "price"
        await update.message.reply_text("Укажи цену в рублях (только число):")
        return

    if state == "price":
        try:
            price = int(text.replace(" ", "").replace(",", ""))
            if not 0 <= price <= 1000000000:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи цену числом, например 15000.")
            return

        context.user_data["price"] = price
        context.user_data["state"] = "photo"
        await update.message.reply_text(
            "Отправь фотографию товара.\n"
            "Или напиши /skip, если фотографии нет."
        )
        return

    if state == "search":
        context.user_data["search_region"] = text
        context.user_data["state"] = "search_category"
        await update.message.reply_text(
            "Выбери категорию:",
            reply_markup=keyboard(["Все категории"] + CATEGORIES)
        )
        return

    if state == "search_category":
        context.user_data["search_category"] = text
        context.user_data["state"] = "search_price"
        await update.message.reply_text(
            "Укажи максимальную цену в рублях или напиши 0, чтобы не ограничивать."
        )
        return

    if state == "search_price":
        try:
            maximum = int(text.replace(" ", ""))
            if maximum < 0:
                raise ValueError
        except ValueError:
            await update.message.reply_text("Введи число или 0.")
            return

        region = context.user_data["search_region"]
        category = context.user_data["search_category"]

        sql = "SELECT * FROM listings WHERE status='approved'"
        params = []

        if region != "Все регионы":
            sql += " AND region=%s"
            params.append(region)

        if category != "Все категории":
            sql += " AND category=%s"
            params.append(category)

        if maximum > 0:
            sql += " AND price<=%s"
            params.append(maximum)

        sql += " ORDER BY created_at DESC LIMIT 20"

        with db() as conn:
            rows = conn.execute(sql, params).fetchall()

        context.user_data.clear()

        if not rows:
            await update.message.reply_text("По этим фильтрам объявлений пока нет.")
            return

        for row in rows:
            caption = (
                f"📦 {row['title']}\n"
                f"💰 {row['price']} ₽\n"
                f"📍 {row['city']}, {row['region']}\n"
                f"📂 {row['category']}\n\n"
                f"{row['description']}\n\n"
                f"Связаться с продавцом: "
                f"@user{row['user_id']}"
            )
            if row["photo"]:
                await update.message.reply_photo(
                    row["photo"], caption=caption
                )
            else:
                await update.message.reply_text(caption)
        return

    await update.message.reply_text(
        "Выбери действие в меню или отправь /start."
    )


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("state") != "photo":
        return

    photo = update.message.photo[-1].file_id
    await save_listing(update, context, photo)


async def skip_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("state") != "photo":
        return
    await save_listing(update, context, None)


async def save_listing(update, context, photo):
    data = context.user_data

    with db() as conn:
        row = conn.execute("""
            INSERT INTO listings
            (user_id, title, description, price, region, city,
             category, photo, status)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending')
            RETURNING id
        """, (
            update.effective_user.id,
            data["title"],
            data["description"],
            data["price"],
            data["region"],
            data["city"],
            data["category"],
            photo
        )).fetchone()

    listing_id = row["id"]

    buttons = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Одобрить", callback_data=f"approve:{listing_id}"),
        InlineKeyboardButton("❌ Отклонить", callback_data=f"reject:{listing_id}")
    ]])

    caption = (
        f"НОВОЕ ОБЪЯВЛЕНИЕ #{listing_id}\n\n"
        f"{data['title']}\n"
        f"Цена: {data['price']} ₽\n"
        f"Регион: {data['region']}\n"
        f"Город: {data['city']}\n"
        f"Категория: {data['category']}\n\n"
        f"{data['description']}\n\n"
        f"ID продавца: {update.effective_user.id}"
    )

    if photo:
        await context.bot.send_photo(
            ADMIN_ID, photo, caption=caption, reply_markup=buttons
        )
    else:
        await context.bot.send_message(
            ADMIN_ID, caption, reply_markup=buttons
        )

    context.user_data.clear()
    await update.message.reply_text(
        "✅ Объявление отправлено на проверку.\n"
        "Оно появится в каталоге только после одобрения."
    )


async def moderation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query

    if update.effective_user.id != ADMIN_ID:
        await query.answer("Нет доступа.", show_alert=True)
        return

    action, listing_id = query.data.split(":")
    status = "approved" if action == "approve" else "rejected"

    with db() as conn:
        row = conn.execute(
            "UPDATE listings SET status=%s WHERE id=%s "
            "AND status='pending' RETURNING user_id",
            (status, int(listing_id))
        ).fetchone()

    await query.answer()

    if not row:
        await query.edit_message_reply_markup(reply_markup=None)
        return

    await context.bot.send_message(
        row["user_id"],
        "✅ Твоё объявление одобрено и опубликовано!"
        if status == "approved"
        else "❌ Твоё объявление отклонено модератором."
    )

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(
        f"Объявление #{listing_id}: {status}"
    )


def main():
    init_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("skip", skip_photo))
    app.add_handler(CallbackQueryHandler(moderation))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    print("Kupiproday9506 bot started!")
    app.run_polling()


if __name__ == "__main__":
    main()
