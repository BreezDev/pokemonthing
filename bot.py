"""
CollectaCon USA Telegram Checkout Bot
"""

import telebot
from telebot import types
from telebot.handler_backends import State, StatesGroup
from telebot.storage import StateMemoryStorage

import database as db
from config import BOT_TOKEN, ADMIN_CHAT_IDS, CURRENCY

# ---------- State machine ----------

state_storage = StateMemoryStorage()
bot = telebot.TeleBot(BOT_TOKEN, state_storage=state_storage, use_class_middlewares=True)


class CheckoutState(StatesGroup):
    full_name = State()
    email = State()
    phone = State()
    address = State()
    city = State()
    state_field = State()
    zip_code = State()
    notes = State()
    confirm = State()


class SearchState(StatesGroup):
    query = State()


# ---------- Keyboards ----------

def main_menu_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("🛍️ Shop", "🔍 Search")
    kb.row("🛒 My Cart", "📦 My Orders")
    kb.row("ℹ️ Help")
    return kb


def back_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("⬅️ Back to Menu")
    return kb


def cancel_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row("❌ Cancel")
    return kb


def categories_kb(categories):
    kb = types.InlineKeyboardMarkup(row_width=2)
    buttons = [types.InlineKeyboardButton(c, callback_data=f"cat:{c}") for c in categories]
    kb.add(*buttons)
    return kb


def products_kb(products, category):
    kb = types.InlineKeyboardMarkup(row_width=1)
    for p in products:
        label = f"{p['name']} — ${p['price']:.2f}"
        kb.add(types.InlineKeyboardButton(label, callback_data=f"prod:{p['id']}"))
    kb.add(types.InlineKeyboardButton("⬅️ Back to Categories", callback_data="show_cats"))
    return kb


def product_detail_kb(product_id):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("➕ Add to Cart", callback_data=f"add:{product_id}:1"),
        types.InlineKeyboardButton("⬅️ Back", callback_data="show_cats"),
    )
    return kb


def cart_kb(cart_items):
    kb = types.InlineKeyboardMarkup(row_width=3)
    for item in cart_items:
        name_short = item["name"][:20]
        kb.add(
            types.InlineKeyboardButton(f"➖", callback_data=f"qty:{item['id']}:-1"),
            types.InlineKeyboardButton(f"{name_short} x{item['quantity']}", callback_data=f"noop"),
            types.InlineKeyboardButton(f"➕", callback_data=f"qty:{item['id']}:1"),
        )
        kb.add(types.InlineKeyboardButton(f"🗑️ Remove", callback_data=f"rem:{item['id']}"))
    kb.add(types.InlineKeyboardButton("✅ Checkout", callback_data="checkout"))
    kb.add(types.InlineKeyboardButton("🗑️ Clear Cart", callback_data="clear_cart"))
    return kb


def confirm_kb():
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("✅ Place Order", callback_data="place_order"),
        types.InlineKeyboardButton("❌ Cancel", callback_data="cancel_checkout"),
    )
    return kb


# ---------- Helpers ----------

def fmt_cart(cart, show_total=True):
    if not cart:
        return "Your cart is empty."
    lines = ["🛒 *Your Cart*\n"]
    total = 0.0
    for item in cart:
        subtotal = item["price"] * item["quantity"]
        total += subtotal
        lines.append(f"• {item['name']} x{item['quantity']} — ${subtotal:.2f}")
    if show_total:
        lines.append(f"\n💰 *Total: ${total:.2f} {CURRENCY}*")
    return "\n".join(lines)


def fmt_order_summary(user_data, cart):
    lines = [
        "📋 *Order Summary*\n",
        fmt_cart(cart, show_total=True),
        "\n📮 *Shipping To:*",
        f"Name: {user_data.get('full_name', '')}",
        f"Email: {user_data.get('email', '')}",
        f"Phone: {user_data.get('phone', '')}",
        f"{user_data.get('address', '')}, {user_data.get('city', '')}, {user_data.get('state', '')} {user_data.get('zip_code', '')}",
    ]
    if user_data.get("notes"):
        lines.append(f"📝 Notes: {user_data['notes']}")
    return "\n".join(lines)


def notify_admins(text):
    for admin_id in ADMIN_CHAT_IDS:
        try:
            bot.send_message(admin_id, text, parse_mode="Markdown")
        except Exception:
            pass


def get_checkout_data(chat_id):
    """Retrieve accumulated checkout fields from bot state data."""
    fields = ["full_name", "email", "phone", "address", "city", "state_field", "zip_code", "notes"]
    data = {}
    for f in fields:
        try:
            with bot.retrieve_data(chat_id, chat_id) as d:
                data[f] = d.get(f, "")
        except Exception:
            data[f] = ""
    return data


# ---------- Command handlers ----------

@bot.message_handler(commands=["start"])
def cmd_start(message):
    db.upsert_user(message.chat.id, message.from_user.username or "")
    bot.send_message(
        message.chat.id,
        (
            "👋 Welcome to *CollectaCon USA Shop Bot*!\n\n"
            "Browse and purchase collectibles from [collectaconusa.com](https://collectaconusa.com) "
            "right here in Telegram.\n\n"
            "Use the menu below to get started:"
        ),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(),
        disable_web_page_preview=True,
    )


@bot.message_handler(commands=["help"])
def cmd_help(message):
    bot.send_message(
        message.chat.id,
        (
            "ℹ️ *CollectaCon USA Bot Help*\n\n"
            "🛍️ *Shop* — browse products by category\n"
            "🔍 *Search* — search for specific items\n"
            "🛒 *My Cart* — view and manage your cart\n"
            "📦 *My Orders* — view order history\n\n"
            "During checkout you'll provide your shipping info and confirm your order. "
            "Our team will then contact you to complete payment and fulfilment.\n\n"
            "Questions? Visit https://collectaconusa.com"
        ),
        parse_mode="Markdown",
        reply_markup=main_menu_kb(),
        disable_web_page_preview=True,
    )


@bot.message_handler(commands=["admin"])
def cmd_admin(message):
    if message.chat.id not in ADMIN_CHAT_IDS:
        return
    orders = db.get_all_orders(20)
    if not orders:
        bot.send_message(message.chat.id, "No orders yet.")
        return
    lines = ["📊 *Recent Orders*\n"]
    for o in orders:
        lines.append(
            f"#{o['id']} | {o['status'].upper()} | ${o['total']:.2f} | {o['full_name']} | {o['created_at'][:16]}"
        )
    bot.send_message(message.chat.id, "\n".join(lines), parse_mode="Markdown")


@bot.message_handler(commands=["setstatus"])
def cmd_setstatus(message):
    if message.chat.id not in ADMIN_CHAT_IDS:
        return
    try:
        _, order_id, status = message.text.split()
        db.update_order_status(int(order_id), status)
        data = db.get_order(int(order_id))
        if data:
            order = data["order"]
            try:
                bot.send_message(
                    order["chat_id"],
                    f"📦 Your order *#{order_id}* status has been updated to: *{status.upper()}*",
                    parse_mode="Markdown",
                )
            except Exception:
                pass
        bot.send_message(message.chat.id, f"✅ Order #{order_id} status set to {status}.")
    except ValueError:
        bot.send_message(message.chat.id, "Usage: /setstatus <order_id> <status>")


# ---------- Text menu routing ----------

@bot.message_handler(func=lambda m: m.text in ("⬅️ Back to Menu", "❌ Cancel", "/cancel"))
def go_home(message):
    bot.delete_state(message.chat.id, message.chat.id)
    bot.send_message(message.chat.id, "Main menu:", reply_markup=main_menu_kb())


@bot.message_handler(func=lambda m: m.text == "🛍️ Shop")
def menu_shop(message):
    send_categories(message.chat.id)


@bot.message_handler(func=lambda m: m.text == "🔍 Search")
def menu_search(message):
    bot.set_state(message.chat.id, SearchState.query, message.chat.id)
    bot.send_message(message.chat.id, "🔍 Enter a search term:", reply_markup=cancel_kb())


@bot.message_handler(func=lambda m: m.text == "🛒 My Cart")
def menu_cart(message):
    send_cart(message.chat.id)


@bot.message_handler(func=lambda m: m.text == "📦 My Orders")
def menu_orders(message):
    orders = db.get_user_orders(message.chat.id)
    if not orders:
        bot.send_message(message.chat.id, "You have no orders yet.", reply_markup=main_menu_kb())
        return
    lines = ["📦 *Your Orders*\n"]
    for o in orders:
        lines.append(f"#{o['id']} — {o['status'].upper()} — ${o['total']:.2f} — {o['created_at'][:10]}")
    bot.send_message(message.chat.id, "\n".join(lines), parse_mode="Markdown", reply_markup=main_menu_kb())


@bot.message_handler(func=lambda m: m.text == "ℹ️ Help")
def menu_help(message):
    cmd_help(message)


# ---------- Search state ----------

@bot.message_handler(state=SearchState.query)
def handle_search(message):
    results = db.search_products(message.text.strip())
    bot.delete_state(message.chat.id, message.chat.id)
    if not results:
        bot.send_message(
            message.chat.id, "No products found. Try a different term.", reply_markup=main_menu_kb()
        )
        return
    kb = types.InlineKeyboardMarkup(row_width=1)
    for p in results:
        kb.add(types.InlineKeyboardButton(
            f"{p['name']} — ${p['price']:.2f}", callback_data=f"prod:{p['id']}"
        ))
    bot.send_message(message.chat.id, f"🔍 Found {len(results)} result(s):", reply_markup=kb)
    bot.send_message(message.chat.id, "Use the menu:", reply_markup=main_menu_kb())


# ---------- Checkout state machine ----------

def ask_checkout_field(chat_id, state, prompt):
    bot.set_state(chat_id, state, chat_id)
    bot.send_message(chat_id, prompt, reply_markup=cancel_kb())


@bot.message_handler(state=CheckoutState.full_name)
def checkout_full_name(message):
    if not message.text or len(message.text.strip()) < 2:
        bot.send_message(message.chat.id, "Please enter your full name.")
        return
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["full_name"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.email, "📧 Enter your email address:")


@bot.message_handler(state=CheckoutState.email)
def checkout_email(message):
    import re
    if not re.match(r"[^@]+@[^@]+\.[^@]+", message.text or ""):
        bot.send_message(message.chat.id, "Please enter a valid email address.")
        return
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["email"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.phone, "📞 Enter your phone number:")


@bot.message_handler(state=CheckoutState.phone)
def checkout_phone(message):
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["phone"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.address, "🏠 Enter your street address:")


@bot.message_handler(state=CheckoutState.address)
def checkout_address(message):
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["address"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.city, "🏙️ Enter your city:")


@bot.message_handler(state=CheckoutState.city)
def checkout_city(message):
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["city"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.state_field, "📍 Enter your state (e.g. CA):")


@bot.message_handler(state=CheckoutState.state_field)
def checkout_state(message):
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["state_field"] = message.text.strip()
    ask_checkout_field(message.chat.id, CheckoutState.zip_code, "📮 Enter your ZIP code:")


@bot.message_handler(state=CheckoutState.zip_code)
def checkout_zip(message):
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["zip_code"] = message.text.strip()
    ask_checkout_field(
        message.chat.id, CheckoutState.notes,
        "📝 Any notes for your order? (type 'none' to skip):"
    )


@bot.message_handler(state=CheckoutState.notes)
def checkout_notes(message):
    notes = message.text.strip()
    if notes.lower() == "none":
        notes = ""
    with bot.retrieve_data(message.chat.id, message.chat.id) as data:
        data["notes"] = notes

    # Show summary
    with bot.retrieve_data(message.chat.id, message.chat.id) as d:
        collected = dict(d)

    cart = db.get_cart(message.chat.id)
    user_data = {
        "full_name": collected.get("full_name", ""),
        "email": collected.get("email", ""),
        "phone": collected.get("phone", ""),
        "address": collected.get("address", ""),
        "city": collected.get("city", ""),
        "state": collected.get("state_field", ""),
        "zip_code": collected.get("zip_code", ""),
        "notes": collected.get("notes", ""),
    }
    summary = fmt_order_summary(user_data, cart)

    bot.set_state(message.chat.id, CheckoutState.confirm, message.chat.id)
    bot.send_message(
        message.chat.id,
        summary + "\n\n_Confirm your order?_",
        parse_mode="Markdown",
        reply_markup=confirm_kb(),
    )


# ---------- Callback handlers ----------

@bot.callback_query_handler(func=lambda c: c.data == "show_cats")
def cb_show_cats(call):
    bot.answer_callback_query(call.id)
    send_categories(call.message.chat.id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("cat:"))
def cb_category(call):
    bot.answer_callback_query(call.id)
    category = call.data[4:]
    products = db.get_products_by_category(category)
    if not products:
        bot.send_message(call.message.chat.id, "No products in this category right now.")
        return
    bot.send_message(
        call.message.chat.id,
        f"📦 *{category}* — {len(products)} item(s):",
        parse_mode="Markdown",
        reply_markup=products_kb(products, category),
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("prod:"))
def cb_product(call):
    bot.answer_callback_query(call.id)
    product_id = int(call.data[5:])
    prod = db.get_product(product_id)
    if not prod:
        bot.answer_callback_query(call.id, "Product not found.")
        return
    text = (
        f"*{prod['name']}*\n\n"
        f"💰 Price: ${prod['price']:.2f} {CURRENCY}\n"
        f"📂 Category: {prod['category']}\n"
    )
    if prod.get("product_url"):
        text += f"🔗 [View on site]({prod['product_url']})\n"

    if prod.get("image_url"):
        try:
            bot.send_photo(
                call.message.chat.id,
                prod["image_url"],
                caption=text,
                parse_mode="Markdown",
                reply_markup=product_detail_kb(product_id),
            )
            return
        except Exception:
            pass
    bot.send_message(
        call.message.chat.id, text, parse_mode="Markdown",
        reply_markup=product_detail_kb(product_id), disable_web_page_preview=True
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("add:"))
def cb_add_to_cart(call):
    _, product_id, qty = call.data.split(":")
    product_id = int(product_id)
    qty = int(qty)
    db.upsert_user(call.message.chat.id, "")
    db.add_to_cart(call.message.chat.id, product_id, qty)
    prod = db.get_product(product_id)
    bot.answer_callback_query(call.id, f"✅ Added {prod['name']} to cart!")
    bot.send_message(
        call.message.chat.id,
        f"✅ *{prod['name']}* added to your cart!\n\nUse 🛒 *My Cart* to view your cart.",
        parse_mode="Markdown",
        reply_markup=main_menu_kb(),
    )


@bot.callback_query_handler(func=lambda c: c.data.startswith("qty:"))
def cb_qty(call):
    _, item_id, delta = call.data.split(":")
    item_id = int(item_id)
    delta = int(delta)
    cart = db.get_cart(call.message.chat.id)
    item = next((i for i in cart if i["id"] == item_id), None)
    if item:
        new_qty = item["quantity"] + delta
        db.update_cart_item(item_id, new_qty)
    bot.answer_callback_query(call.id)
    send_cart(call.message.chat.id, edit_message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data.startswith("rem:"))
def cb_remove(call):
    item_id = int(call.data[4:])
    db.remove_cart_item(item_id)
    bot.answer_callback_query(call.id, "Removed from cart.")
    send_cart(call.message.chat.id, edit_message_id=call.message.message_id)


@bot.callback_query_handler(func=lambda c: c.data == "clear_cart")
def cb_clear_cart(call):
    db.clear_cart(call.message.chat.id)
    bot.answer_callback_query(call.id, "Cart cleared.")
    bot.edit_message_text(
        "🛒 Your cart has been cleared.",
        call.message.chat.id, call.message.message_id
    )


@bot.callback_query_handler(func=lambda c: c.data == "checkout")
def cb_checkout(call):
    bot.answer_callback_query(call.id)
    cart = db.get_cart(call.message.chat.id)
    if not cart:
        bot.send_message(call.message.chat.id, "Your cart is empty.")
        return
    # Pre-fill from saved user profile
    user = db.get_user(call.message.chat.id)
    bot.set_state(call.message.chat.id, CheckoutState.full_name, call.message.chat.id)
    if user:
        with bot.retrieve_data(call.message.chat.id, call.message.chat.id) as d:
            d["full_name"] = user.get("full_name") or ""
            d["email"] = user.get("email") or ""
            d["phone"] = user.get("phone") or ""
            d["address"] = user.get("address") or ""
            d["city"] = user.get("city") or ""
            d["state_field"] = user.get("state") or ""
            d["zip_code"] = user.get("zip_code") or ""
            d["notes"] = ""
    bot.send_message(
        call.message.chat.id,
        "📝 Let's get your shipping info.\n\n👤 Enter your full name:",
        reply_markup=cancel_kb(),
    )


@bot.callback_query_handler(func=lambda c: c.data == "place_order")
def cb_place_order(call):
    bot.answer_callback_query(call.id)
    with bot.retrieve_data(call.message.chat.id, call.message.chat.id) as d:
        collected = dict(d)

    cart = db.get_cart(call.message.chat.id)
    if not cart:
        bot.send_message(call.message.chat.id, "Your cart is empty. Cannot place order.")
        bot.delete_state(call.message.chat.id, call.message.chat.id)
        return

    order_id = db.create_order(
        chat_id=call.message.chat.id,
        full_name=collected.get("full_name", ""),
        email=collected.get("email", ""),
        phone=collected.get("phone", ""),
        address=collected.get("address", ""),
        city=collected.get("city", ""),
        state=collected.get("state_field", ""),
        zip_code=collected.get("zip_code", ""),
        notes=collected.get("notes", ""),
    )

    # Save shipping info to user profile for future orders
    user_fields = {
        "full_name": collected.get("full_name", ""),
        "email": collected.get("email", ""),
        "phone": collected.get("phone", ""),
        "address": collected.get("address", ""),
        "city": collected.get("city", ""),
        "state": collected.get("state_field", ""),
        "zip_code": collected.get("zip_code", ""),
    }
    for field, value in user_fields.items():
        if value:
            db.update_user_field(call.message.chat.id, field, value)

    bot.delete_state(call.message.chat.id, call.message.chat.id)

    order_data = db.get_order(order_id)
    order = order_data["order"]
    items = order_data["items"]

    # Confirm to customer
    lines = [
        f"🎉 *Order #{order_id} Confirmed!*\n",
        "Thank you for your order! Our team will reach out to you at "
        f"`{order['email']}` to arrange payment and shipping.\n",
        "*Items ordered:*",
    ]
    for item in items:
        lines.append(f"• {item['product_name']} x{item['quantity']} — ${item['price'] * item['quantity']:.2f}")
    lines.append(f"\n💰 *Total: ${order['total']:.2f} {CURRENCY}*")
    lines.append(f"\n📮 Shipping to: {order['address']}, {order['city']}, {order['state']} {order['zip_code']}")

    bot.send_message(
        call.message.chat.id, "\n".join(lines), parse_mode="Markdown", reply_markup=main_menu_kb()
    )

    # Notify admins
    admin_lines = [
        f"🛒 *New Order #{order_id}*",
        f"Customer: {order['full_name']} (@{db.get_user(call.message.chat.id).get('username', 'N/A')})",
        f"Email: {order['email']}",
        f"Phone: {order['phone']}",
        f"Ship to: {order['address']}, {order['city']}, {order['state']} {order['zip_code']}",
        "",
        "*Items:*",
    ]
    for item in items:
        admin_lines.append(f"• {item['product_name']} x{item['quantity']} — ${item['price'] * item['quantity']:.2f}")
    admin_lines.append(f"\n💰 *Total: ${order['total']:.2f}*")
    if order.get("notes"):
        admin_lines.append(f"📝 Notes: {order['notes']}")
    admin_lines.append(f"\nUse /setstatus {order_id} <status> to update.")

    notify_admins("\n".join(admin_lines))


@bot.callback_query_handler(func=lambda c: c.data == "cancel_checkout")
def cb_cancel_checkout(call):
    bot.answer_callback_query(call.id)
    bot.delete_state(call.message.chat.id, call.message.chat.id)
    bot.send_message(call.message.chat.id, "❌ Checkout cancelled.", reply_markup=main_menu_kb())


@bot.callback_query_handler(func=lambda c: c.data == "noop")
def cb_noop(call):
    bot.answer_callback_query(call.id)


# ---------- Internal helpers ----------

def send_categories(chat_id):
    categories = db.get_categories()
    if not categories:
        bot.send_message(
            chat_id,
            (
                "⚠️ No products loaded yet.\n\n"
                "Run the scraper first:\n`python scraper.py`\n\n"
                "Or visit https://collectaconusa.com directly."
            ),
            parse_mode="Markdown",
            reply_markup=main_menu_kb(),
        )
        return
    bot.send_message(
        chat_id,
        "📂 *Shop by Category* — choose one:",
        parse_mode="Markdown",
        reply_markup=categories_kb(categories),
    )


def send_cart(chat_id, edit_message_id=None):
    cart = db.get_cart(chat_id)
    text = fmt_cart(cart)
    if not cart:
        if edit_message_id:
            try:
                bot.edit_message_text(text, chat_id, edit_message_id)
            except Exception:
                bot.send_message(chat_id, text, reply_markup=main_menu_kb())
        else:
            bot.send_message(chat_id, text, reply_markup=main_menu_kb())
        return

    kb = cart_kb(cart)
    if edit_message_id:
        try:
            bot.edit_message_text(text, chat_id, edit_message_id, parse_mode="Markdown", reply_markup=kb)
            return
        except Exception:
            pass
    bot.send_message(chat_id, text, parse_mode="Markdown", reply_markup=kb)


# ---------- Fallback ----------

@bot.message_handler(func=lambda m: True)
def fallback(message):
    bot.send_message(
        message.chat.id,
        "Use the menu below or type /start to restart.",
        reply_markup=main_menu_kb(),
    )


# ---------- Entry point ----------

if __name__ == "__main__":
    db.init_db()
    print("CollectaCon USA bot starting...")
    bot.infinity_polling(timeout=30, long_polling_timeout=20)
