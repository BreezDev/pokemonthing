import os

BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
ADMIN_CHAT_IDS = [int(x) for x in os.environ.get("ADMIN_CHAT_IDS", "0").split(",") if x.strip().isdigit()]
DB_PATH = os.environ.get("DB_PATH", "collectacon.db")
SITE_URL = "https://collectaconusa.com"
SHOP_URL = "https://collectaconusa.com/shop"
CURRENCY = "USD"
