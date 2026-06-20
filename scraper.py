"""
Scrapes products from collectaconusa.com and stores them in the local DB.
Run this script on a schedule (e.g. PythonAnywhere scheduled task, daily).
"""

import re
import requests
from bs4 import BeautifulSoup
from database import upsert_product, init_db
from config import SHOP_URL, SITE_URL

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def _get(url, **kwargs):
    resp = SESSION.get(url, timeout=15, **kwargs)
    resp.raise_for_status()
    return resp


def scrape_category_urls():
    """Return list of (category_name, url) from the main shop page."""
    soup = BeautifulSoup(_get(SHOP_URL).text, "html.parser")
    cats = []

    # WooCommerce product-category widgets / nav
    for a in soup.select("ul.product-categories li a, .widget_product_categories li a"):
        name = a.get_text(strip=True)
        href = a.get("href", "")
        if href and name:
            cats.append((name, href))

    # Also try shop page itself as fallback category
    if not cats:
        cats.append(("All Products", SHOP_URL))

    return cats


def scrape_products_from_page(url, category):
    """Yield product dicts from a single WooCommerce listing page."""
    soup = BeautifulSoup(_get(url).text, "html.parser")

    for article in soup.select("li.product, .product-small, .product"):
        try:
            # Name
            name_el = article.select_one(".woocommerce-loop-product__title, h2.woo-product-title, h3")
            if not name_el:
                continue
            name = name_el.get_text(strip=True)

            # Price
            price_el = article.select_one(".price ins .woocommerce-Price-amount, .price .woocommerce-Price-amount")
            if not price_el:
                price_el = article.select_one(".price")
            raw_price = price_el.get_text(strip=True) if price_el else "0"
            price = _parse_price(raw_price)

            # Product URL
            link_el = article.select_one("a.woocommerce-loop-product__link, a")
            product_url = link_el.get("href", "") if link_el else ""

            # Image
            img_el = article.select_one("img")
            image_url = ""
            if img_el:
                image_url = img_el.get("data-src") or img_el.get("src") or ""

            # SKU — derive from URL slug
            sku = _slug_from_url(product_url) or name.lower().replace(" ", "-")

            # Stock
            out_of_stock = bool(article.select_one(".out-of-stock, .outofstock"))
            in_stock = 0 if out_of_stock else 1

            yield {
                "sku": sku,
                "name": name,
                "price": price,
                "category": category,
                "image_url": image_url,
                "product_url": product_url,
                "in_stock": in_stock,
            }
        except Exception:
            continue


def scrape_product_detail(product_url):
    """Fetch extra details (SKU, description) from a product detail page."""
    try:
        soup = BeautifulSoup(_get(product_url).text, "html.parser")
        sku_el = soup.select_one(".sku")
        sku = sku_el.get_text(strip=True) if sku_el else None
        return {"sku": sku}
    except Exception:
        return {}


def _next_page_url(soup):
    nxt = soup.select_one("a.next.page-numbers")
    return nxt["href"] if nxt else None


def _parse_price(raw):
    nums = re.findall(r"[\d,]+\.?\d*", raw.replace(",", ""))
    if nums:
        return float(nums[-1])
    return 0.0


def _slug_from_url(url):
    parts = [p for p in url.rstrip("/").split("/") if p]
    return parts[-1] if parts else ""


def run_scrape(max_pages_per_category=10):
    init_db()
    print(f"[scraper] fetching categories from {SHOP_URL}")
    try:
        categories = scrape_category_urls()
    except Exception as e:
        print(f"[scraper] failed to fetch categories: {e}")
        # Fallback — scrape main shop
        categories = [("Collectibles", SHOP_URL)]

    total = 0
    for cat_name, cat_url in categories:
        print(f"[scraper] category: {cat_name}")
        page_url = cat_url
        pages = 0
        while page_url and pages < max_pages_per_category:
            try:
                soup = BeautifulSoup(_get(page_url).text, "html.parser")
                count = 0
                for prod in scrape_products_from_page(page_url, cat_name):
                    upsert_product(**prod)
                    count += 1
                print(f"  page {pages+1}: {count} products")
                total += count
                page_url = _next_page_url(soup)
                pages += 1
            except Exception as e:
                print(f"  error on page {page_url}: {e}")
                break

    print(f"[scraper] done. total products upserted: {total}")
    return total


if __name__ == "__main__":
    run_scrape()
