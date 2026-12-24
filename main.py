
import os
import sqlite3
import logging

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    LabeledPrice,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    PreCheckoutQueryHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

# =========================
# SETTINGS
# =========================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_ID = 8860487743

STORE_NAME = "ALI STORE"

PACKAGES = {
    "100": {"diamonds": 100, "stars": 75},
    "200": {"diamonds": 200, "stars": 150},
    "550": {"diamonds": 550, "stars": 400},
    "1100": {"diamonds": 1100, "stars": 850},
    "2200": {"diamonds": 2200, "stars": 5000},
}

WAITING_ID = 1

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)

# =========================
# DATABASE
# =========================

def db():
    conn = sqlite3.connect("ali_store.db")
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            username TEXT,
            player_id TEXT,
            diamonds INTEGER,
            stars INTEGER,
            status TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def create_order(user, player_id, pack, status):
    conn = db()
    cur = conn.execute("""
        INSERT INTO orders
        (user_id, username, player_id, diamonds, stars, status)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user.id,
        user.username or "بدون username",
        player_id,
        pack["diamonds"],
        pack["stars"],
        status,
    ))
    order_id = cur.lastrowid
    conn.commit()
    conn.close()
    return order_id


def get_pending_orders():
    conn = db()
    rows = conn.execute("""
        SELECT * FROM orders
        WHERE status IN ('بانتظار الشحن', 'طلب مجاني - بانتظار الشحن')
        ORDER BY id DESC LIMIT 20
    """).fetchall()
    conn.close()
    return rows


# =========================
# KEYBOARDS
# =========================

def main_keyboard(user_id):
    buttons = [
        ["💎 متجر الجواهر"],
        ["📦 طلباتي", "👤 حسابي"],
        ["📞 الدعم", "ℹ️ معلومات المتجر"],
    ]

    if user_id == ADMIN_ID:
        buttons.append(["👑 لوحة الإدارة"])

    return ReplyKeyboardMarkup(
        buttons,
        resize_keyboard=True
    )


def packages_keyboard():
    buttons = []

    for key, pack in PACKAGES.items():
        buttons.append([
            InlineKeyboardButton(
                f"💎 {pack['diamonds']} جوهرة — {pack['stars']} ⭐",
                callback_data=f"pack_{key}"
            )
        ])

    buttons.append([
        InlineKeyboardButton("🔙 رجوع", callback_data="home")
    ])

    return InlineKeyboardMarkup(buttons)


def admin_order_keyboard(order_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ تم الشحن",
                callback_data=f"shipped_{order_id}"
            ),
            InlineKeyboardButton(
                "❌ رفض الطلب",
                callback_data=f"reject_{order_id}"
            ),
        ]
    ])


# =========================
# START
# =========================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    text = (
        f"💎 أهلاً بك في {STORE_NAME}\n\n"
        "متجر شحن جواهر فري فاير.\n"
        "اختر الخدمة التي تريدها من القائمة 👇"
    )

    await update.message.reply_text(
        text,
        reply_markup=main_keyboard(user.id)
    )


# =========================
# HOME MENU
# =========================

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = update.message.text

    if text == "💎 متجر الجواهر":
        await update.message.reply_text(
            "💎 اختر باقة الجواهر المناسبة:",
            reply_markup=packages_keyboard()
        )

    elif text == "📦 طلباتي":
        conn = db()
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10",
            (user.id,)
        ).fetchall()
        conn.close()

        if not rows:
            await update.message.reply_text("ليس لديك طلبات حتى الآن.")
            return

        result = "📦 طلباتك:\n\n"
        for order in rows:
            result += (
                f"رقم الطلب: #{order['id']}\n"
                f"💎 الجواهر: {order['diamonds']}\n"
                f"🆔 ID: {order['player_id']}\n"
                f"الحالة: {order['status']}\n\n"
            )

        await update.message.reply_text(result)

    elif text == "👤 حسابي":
        await update.message.reply_text(
            f"👤 حسابك\n"
            f"الاسم: {user.first_name}\n"
            f"Telegram ID: {user.id}"
        )

    elif text == "📞 الدعم":
        await update.message.reply_text(
            "📞 للدعم والاستفسار تواصل مع إدارة المتجر."
        )

    elif text == "ℹ️ معلومات المتجر":
        await update.message.reply_text(
            "💎 ALI STORE\n"
            "متجر طلبات شحن جواهر فري فاير.\n"
            "يتم تنفيذ الطلبات يدوياً بعد تأكيد الدفع."
        )

    elif text == "👑 لوحة الإدارة" and user.id == ADMIN_ID:
        await admin_panel(update, context)


# =========================
# SELECT PACKAGE
# =========================

async def select_package(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    key = query.data.replace("pack_", "")
    pack = PACKAGES.get(key)

    if not pack:
        await query.message.reply_text("الباقة غير موجودة.")
        return ConversationHandler.END

    context.user_data["selected_pack"] = pack

    await query.message.reply_text(
        f"💎 اخترت {pack['diamonds']} جوهرة.\n\n"
        "أرسل الآن Player ID الخاص بحساب فري فاير:"
    )

    return WAITING_ID


# =========================
# RECEIVE PLAYER ID
# =========================

async def receive_player_id(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    player_id = update.message.text.strip()
    pack = context.user_data.get("selected_pack")

    if not pack:
        await update.message.reply_text("حدث خطأ. ابدأ طلباً جديداً.")
        return ConversationHandler.END

    if not player_id.isdigit() or not (5 <= len(player_id) <= 20):
        await update.message.reply_text(
            "❌ ID غير صالح. أرسل رقم Player ID صحيحاً:"
        )
        return WAITING_ID

    context.user_data["player_id"] = player_id

    # OWNER: FREE ORDER
    if user.id == ADMIN_ID:
        order_id = create_order(
            user,
            player_id,
            pack,
            "طلب مجاني - بانتظار الشحن"
        )

        await update.message.reply_text(
            f"👑 تم تسجيل طلبك المجاني!\n\n"
            f"رقم الطلب: #{order_id}\n"
            f"💎 الجواهر: {pack['diamonds']}\n"
            f"🆔 Player ID: {player_id}\n"
            "الحالة: بانتظار تنفيذ الشحن.",
            reply_markup=main_keyboard(user.id)
        )

        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"👑 طلب مجاني جديد #{order_id}\n"
                f"💎 الجواهر: {pack['diamonds']}\n"
                f"🆔 Player ID: {player_id}\n"
                f"صاحب الطلب: {user.first_name}"
            ),
            reply_markup=admin_order_keyboard(order_id)
        )

        context.user_data.pop("selected_pack", None)
        context.user_data.pop("player_id", None)
        return ConversationHandler.END

    # CUSTOMER: TELEGRAM STARS PAYMENT
    await context.bot.send_invoice(
        chat_id=user.id,
        title=f"{pack['diamonds']} Free Fire Diamonds",
        description=f"طلب شحن {pack['diamonds']} جوهرة إلى ID: {player_id}",
        payload=f"ali_{pack['diamonds']}_{player_id}",
        provider_token="",
        currency="XTR",
        prices=[
            LabeledPrice(
                f"{pack['diamonds']} Diamonds",
                pack["stars"]
            )
        ],
    )

    return ConversationHandler.END


# =========================
# PAYMENT
# =========================

async def precheckout(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.pre_checkout_query

    await query.answer(ok=True)


async def successful_payment(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user
    payment = update.message.successful_payment

    payload = payment.invoice_payload

    try:
        _, diamonds_text, player_id = payload.split("_", 2)
        diamonds = int(diamonds_text)
    except (ValueError, AttributeError):
        await update.message.reply_text(
            "وصل إشعار دفع، لكن تعذر قراءة بيانات الطلب. تواصل مع الإدارة."
        )
        return

    pack = next(
        (p for p in PACKAGES.values() if p["diamonds"] == diamonds),
        None
    )

    if not pack or payment.currency != "XTR":
        await update.message.reply_text(
            "تعذر التحقق من تفاصيل الطلب. تواصل مع الإدارة."
        )
        return

    if payment.total_amount != pack["stars"]:
        await update.message.reply_text(
            "مبلغ الدفع غير مطابق للباقة. تواصل مع الإدارة."
        )
        return

    order_id = create_order(
        user,
        player_id,
        pack,
        "بانتظار الشحن"
    )

    await update.message.reply_text(
        f"✅ تم تأكيد الدفع بنجاح!\n\n"
        f"رقم الطلب: #{order_id}\n"
        f"💎 الجواهر: {diamonds}\n"
        f"🆔 Player ID: {player_id}\n"
        "⏳ طلبك الآن بانتظار تنفيذ الشحن يدوياً."
    )

    await context.bot.send_message(
        chat_id=ADMIN_ID,
        text=(
            f"📦 طلب مدفوع جديد #{order_id}\n\n"
            f"👤 المستخدم: {user.first_name}\n"
            f"🆔 Telegram ID: {user.id}\n"
            f"🎮 Player ID: {player_id}\n"
            f"💎 الجواهر: {diamonds}\n"
            f"⭐ المدفوع: {payment.total_amount}\n"
            "الحالة: بانتظار الشحن."
        ),
        reply_markup=admin_order_keyboard(order_id)
    )


# =========================
# ADMIN PANEL
# =========================

async def admin_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    user = update.effective_user

    if user.id != ADMIN_ID:
        return

    rows = get_pending_orders()

    if not rows:
        await update.message.reply_text(
            "👑 لوحة الإدارة\n\nلا توجد طلبات معلقة."
        )
        return

    await update.message.reply_text(
        f"👑 لوحة الإدارة\n\nعدد الطلبات المعلقة: {len(rows)}"
    )

    for order in rows:
        await context.bot.send_message(
            chat_id=ADMIN_ID,
            text=(
                f"📦 الطلب #{order['id']}\n"
                f"👤 المستخدم: {order['username']}\n"
                f"🆔 Player ID: {order['player_id']}\n"
                f"💎 الجواهر: {order['diamonds']}\n"
                f"⭐ السعر: {order['stars']}\n"
                f"الحالة: {order['status']}"
            ),
            reply_markup=admin_order_keyboard(order["id"])
        )


# =========================
# ADMIN ORDER ACTIONS
# =========================

async def order_action(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    user = query.from_user

    await query.answer()

    if user.id != ADMIN_ID:
        await query.answer("غير مسموح لك.", show_alert=True)
        return

    action, order_id_text = query.data.split("_", 1)
    order_id = int(order_id_text)

    conn = db()
    order = conn.execute(
        "SELECT * FROM orders WHERE id=?",
        (order_id,)
    ).fetchone()

    if not order:
        conn.close()
        await query.message.reply_text("الطلب غير موجود.")
        return

    if action == "shipped":
        status = "تم الشحن"
    else:
        status = "مرفوض"

    conn.execute(
        "UPDATE orders SET status=? WHERE id=?",
        (status, order_id)
    )
    conn.commit()
    conn.close()

    await query.edit_message_text(
        f"📦 الطلب #{order_id}\nالحالة الجديدة: {status}"
    )

    await context.bot.send_message(
        chat_id=order["user_id"],
        text=(
            f"📦 تحديث طلبك #{order_id}\n\n"
            f"الحالة: {status}"
        )
    )


# =========================
# CANCEL
# =========================

async def cancel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    context.user_data.pop("selected_pack", None)
    context.user_data.pop("player_id", None)

    await update.message.reply_text(
        "تم إلغاء الطلب.",
        reply_markup=main_keyboard(update.effective_user.id)
    )

    return ConversationHandler.END


# =========================
# MAIN
# =========================

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing!")

    init_db()

    app = Application.builder().token(TOKEN).build()

    conversation = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                select_package,
                pattern=r"^pack_"
            )
        ],
        states={
            WAITING_ID: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND,
                    receive_player_id
                )
            ]
        },
        fallbacks=[
            CommandHandler("cancel", cancel)
        ],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))

    app.add_handler(conversation)

    app.add_handler(
        CallbackQueryHandler(
            order_action,
            pattern=r"^(shipped|reject)_"
        )
    )

    app.add_handler(
        CallbackQueryHandler(
            lambda update, context: update.callback_query.answer(),
            pattern=r"^home$"
        )
    )

    app.add_handler(
        MessageHandler(
            filters.SUCCESSFUL_PAYMENT,
            successful_payment
        )
    )

    app.add_handler(
        PreCheckoutQueryHandler(precheckout)
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            menu
        )
    )

    print("ALI STORE is running...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
