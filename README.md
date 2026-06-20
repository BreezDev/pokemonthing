# CollectaCon USA Telegram Checkout Bot

A Telegram bot that lets customers browse and order products from [collectaconusa.com](https://collectaconusa.com), powered by **pyTelegramBotAPI** and **SQLite3**, deployable on **PythonAnywhere**.

## Features

- Browse products by category (scraped live from collectaconusa.com)
- Search products by keyword
- Add/remove items, adjust quantities in cart
- Full checkout flow: name → email → phone → address → confirmation
- Order history per user
- Shipping info saved for repeat customers
- Admin notifications on new orders
- Admin `/setstatus` command to update order status and notify customer

---

## Setup

### 1. Clone the repo on PythonAnywhere

Open a **Bash console** on PythonAnywhere and run:

```bash
git clone https://github.com/breezdev/pokemonthing.git
cd pokemonthing
pip3.10 install --user -r requirements.txt
```

### 2. Create your Telegram bot

1. Message [@BotFather](https://t.me/BotFather) on Telegram
2. Use `/newbot` to create a bot and get your **BOT_TOKEN**

### 3. Configure environment variables

Set these in your PythonAnywhere **WSGI config** or a `.env` loader:

| Variable | Description |
|---|---|
| `BOT_TOKEN` | Your Telegram bot token from BotFather |
| `ADMIN_CHAT_IDS` | Comma-separated Telegram chat IDs of admins (e.g. `123456,789012`) |
| `DB_PATH` | Path to SQLite database file (default: `collectacon.db`) |

Find your Telegram chat ID by messaging [@userinfobot](https://t.me/userinfobot).

### 4. Scrape products

```bash
python scraper.py
```

This fetches all products from collectaconusa.com and stores them in the SQLite DB.

**Set up a scheduled task on PythonAnywhere** to re-run the scraper daily so your product list stays fresh:
- Go to **Tasks** tab → Add a daily task:  
  `cd /home/yourusername/pokemonthing && python scraper.py`

### 5. Run the bot

#### As an always-on task (PythonAnywhere paid plan)

Go to the **Tasks** tab → **Always-on tasks**:
```
/home/yourusername/pokemonthing/run_bot.sh
```

Create `run_bot.sh`:
```bash
#!/bin/bash
cd /home/yourusername/pokemonthing
BOT_TOKEN="YOUR_TOKEN" ADMIN_CHAT_IDS="YOUR_CHAT_ID" python bot.py
```
```bash
chmod +x run_bot.sh
```

#### Free plan (manual polling)

On the free plan, open a **Bash console** and run:
```bash
BOT_TOKEN="YOUR_TOKEN" ADMIN_CHAT_IDS="YOUR_CHAT_ID" python bot.py
```

> Note: Free plan consoles time out after ~15 min of inactivity. Use a paid plan for 24/7 uptime.

---

## Admin Commands

| Command | Description |
|---|---|
| `/admin` | List the 20 most recent orders |
| `/setstatus <order_id> <status>` | Update order status and notify customer |

**Available statuses:** `pending`, `confirmed`, `processing`, `shipped`, `delivered`, `cancelled`

---

## File Structure

```
bot.py          — main Telegram bot (polling loop, all handlers)
database.py     — SQLite schema, all DB read/write functions
scraper.py      — scrapes collectaconusa.com product catalog
config.py       — reads BOT_TOKEN, ADMIN_CHAT_IDS, DB_PATH from env
requirements.txt
README.md
```

---

## How the checkout flow works

1. Customer browses categories → selects a product → adds to cart
2. Customer taps **🛒 My Cart** → taps **✅ Checkout**
3. Bot collects: full name → email → phone → street address → city → state → ZIP → notes
4. Bot shows order summary with **Place Order** / **Cancel** buttons
5. On confirmation:
   - Order is saved to SQLite DB
   - Customer receives a confirmation message
   - All admins receive a full order notification
6. Admin processes order offline and uses `/setstatus` to update the customer

---

## Database Schema

- **users** — customer profiles (chat_id, name, email, phone, address)
- **products** — scraped product catalog (name, price, category, stock, URL)
- **cart_items** — active carts (per user, per product, quantity)
- **orders** — placed orders with shipping info and totals
- **order_items** — line items per order (snapshot of product name/price)
