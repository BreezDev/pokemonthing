import sqlite3
from config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            chat_id     INTEGER PRIMARY KEY,
            username    TEXT,
            full_name   TEXT,
            email       TEXT,
            phone       TEXT,
            address     TEXT,
            city        TEXT,
            state       TEXT,
            zip_code    TEXT,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS products (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sku         TEXT UNIQUE,
            name        TEXT NOT NULL,
            price       REAL NOT NULL,
            category    TEXT,
            image_url   TEXT,
            product_url TEXT,
            in_stock    INTEGER DEFAULT 1,
            updated_at  DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS cart_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id     INTEGER NOT NULL,
            product_id  INTEGER NOT NULL,
            quantity    INTEGER NOT NULL DEFAULT 1,
            added_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (chat_id)    REFERENCES users(chat_id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id     INTEGER NOT NULL,
            status      TEXT NOT NULL DEFAULT 'pending',
            full_name   TEXT,
            email       TEXT,
            phone       TEXT,
            address     TEXT,
            city        TEXT,
            state       TEXT,
            zip_code    TEXT,
            subtotal    REAL,
            shipping    REAL DEFAULT 0,
            total       REAL,
            notes       TEXT,
            created_at  DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (chat_id) REFERENCES users(chat_id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id    INTEGER NOT NULL,
            product_id  INTEGER NOT NULL,
            product_name TEXT,
            price       REAL,
            quantity    INTEGER,
            FOREIGN KEY (order_id)   REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );
    """)

    conn.commit()
    conn.close()


# ---------- User helpers ----------

def upsert_user(chat_id, username):
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO users (chat_id, username) VALUES (?, ?)",
        (chat_id, username),
    )
    conn.execute(
        "UPDATE users SET username=? WHERE chat_id=?",
        (username, chat_id),
    )
    conn.commit()
    conn.close()


def get_user(chat_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE chat_id=?", (chat_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_user_field(chat_id, field, value):
    allowed = {"full_name", "email", "phone", "address", "city", "state", "zip_code"}
    if field not in allowed:
        raise ValueError(f"Unknown field: {field}")
    conn = get_conn()
    conn.execute(f"UPDATE users SET {field}=? WHERE chat_id=?", (value, chat_id))
    conn.commit()
    conn.close()


# ---------- Product helpers ----------

def upsert_product(sku, name, price, category, image_url, product_url, in_stock=1):
    conn = get_conn()
    conn.execute("""
        INSERT INTO products (sku, name, price, category, image_url, product_url, in_stock)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(sku) DO UPDATE SET
            name=excluded.name,
            price=excluded.price,
            category=excluded.category,
            image_url=excluded.image_url,
            product_url=excluded.product_url,
            in_stock=excluded.in_stock,
            updated_at=CURRENT_TIMESTAMP
    """, (sku, name, price, category, image_url, product_url, in_stock))
    conn.commit()
    conn.close()


def get_categories():
    conn = get_conn()
    rows = conn.execute(
        "SELECT DISTINCT category FROM products WHERE in_stock=1 ORDER BY category"
    ).fetchall()
    conn.close()
    return [r["category"] for r in rows if r["category"]]


def get_products_by_category(category):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM products WHERE category=? AND in_stock=1 ORDER BY name",
        (category,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_product(product_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def search_products(query):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM products WHERE in_stock=1 AND (name LIKE ? OR category LIKE ?) LIMIT 20",
        (f"%{query}%", f"%{query}%"),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------- Cart helpers ----------

def add_to_cart(chat_id, product_id, quantity=1):
    conn = get_conn()
    existing = conn.execute(
        "SELECT id, quantity FROM cart_items WHERE chat_id=? AND product_id=?",
        (chat_id, product_id),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE cart_items SET quantity=quantity+? WHERE id=?",
            (quantity, existing["id"]),
        )
    else:
        conn.execute(
            "INSERT INTO cart_items (chat_id, product_id, quantity) VALUES (?, ?, ?)",
            (chat_id, product_id, quantity),
        )
    conn.commit()
    conn.close()


def get_cart(chat_id):
    conn = get_conn()
    rows = conn.execute("""
        SELECT ci.id, ci.quantity, p.id as product_id, p.name, p.price, p.image_url
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        WHERE ci.chat_id=?
    """, (chat_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_cart_item(item_id, quantity):
    conn = get_conn()
    if quantity <= 0:
        conn.execute("DELETE FROM cart_items WHERE id=?", (item_id,))
    else:
        conn.execute("UPDATE cart_items SET quantity=? WHERE id=?", (quantity, item_id))
    conn.commit()
    conn.close()


def remove_cart_item(item_id):
    conn = get_conn()
    conn.execute("DELETE FROM cart_items WHERE id=?", (item_id,))
    conn.commit()
    conn.close()


def clear_cart(chat_id):
    conn = get_conn()
    conn.execute("DELETE FROM cart_items WHERE chat_id=?", (chat_id,))
    conn.commit()
    conn.close()


def cart_total(chat_id):
    cart = get_cart(chat_id)
    return sum(item["price"] * item["quantity"] for item in cart)


# ---------- Order helpers ----------

def create_order(chat_id, full_name, email, phone, address, city, state, zip_code, notes=""):
    cart = get_cart(chat_id)
    if not cart:
        return None
    subtotal = sum(i["price"] * i["quantity"] for i in cart)
    shipping = 0.0  # free shipping or calculate separately
    total = subtotal + shipping

    conn = get_conn()
    cur = conn.execute("""
        INSERT INTO orders (chat_id, full_name, email, phone, address, city, state, zip_code,
                            subtotal, shipping, total, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (chat_id, full_name, email, phone, address, city, state, zip_code,
          subtotal, shipping, total, notes))
    order_id = cur.lastrowid

    for item in cart:
        conn.execute("""
            INSERT INTO order_items (order_id, product_id, product_name, price, quantity)
            VALUES (?, ?, ?, ?, ?)
        """, (order_id, item["product_id"], item["name"], item["price"], item["quantity"]))

    conn.commit()
    conn.close()
    clear_cart(chat_id)
    return order_id


def get_order(order_id):
    conn = get_conn()
    order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    items = conn.execute(
        "SELECT * FROM order_items WHERE order_id=?", (order_id,)
    ).fetchall()
    conn.close()
    if not order:
        return None
    return {"order": dict(order), "items": [dict(i) for i in items]}


def get_user_orders(chat_id):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM orders WHERE chat_id=? ORDER BY created_at DESC LIMIT 10",
        (chat_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_order_status(order_id, status):
    conn = get_conn()
    conn.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
    conn.commit()
    conn.close()


def get_all_orders(limit=50):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
