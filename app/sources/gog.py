"""Direct GOG.com Store Catalog API integration."""

import logging
import re
from typing import Dict, List, Optional
import requests

from ..money import (
    REGION_CURRENCY_MAP,
    SUPPORTED_CURRENCIES,
    minor_to_major,
    normalize_currency,
    normalize_region,
    parse_store_price_minor,
    to_minor_units,
)

logger = logging.getLogger(__name__)

GOG_CATALOG_URL = "https://catalog.gog.com/v1/catalog"
GOG_MAX_LIMIT = 48
HEADERS = {
    "User-Agent": "GameDealsAssistant/1.0 (+https://github.com/Eqziz/game-deals-assistant)",
    "Accept": "application/json",
}


def _parse_discount(discount_str: Optional[str], sale_price_minor: int, normal_price_minor: int) -> float:
    if discount_str:
        match = re.search(r"(\d+)", str(discount_str))
        if match:
            return float(match.group(1))
    if normal_price_minor > sale_price_minor >= 0:
        return round((1 - sale_price_minor / normal_price_minor) * 100, 2)
    return 0.0


def fetch_gog_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 48,
    region: str = "US",
    currency: Optional[str] = None,
) -> Dict:
    """Fetch discounted games directly from GOG's public catalog API."""
    norm_region = normalize_region(region)
    target_currency = normalize_currency(currency, norm_region)
    max_price_minor = to_minor_units(max_price) if max_price is not None else None

    limit = min(max(1, page_size), GOG_MAX_LIMIT)
    gog_page = max(0, page) + 1

    params: Dict[str, str | int] = {
        "limit": limit,
        "page": gog_page,
        "discounted": "eq:true",
        "order": "desc:bestselling",
        "productType": "in:game,pack",
        "countryCode": norm_region,
        "currencyCode": target_currency,
        "locale": "en-US",
    }

    if title:
        params["query"] = f"like:{title.strip()}"

    if free_only:
        params["price"] = "between:0,0"
    elif max_price is not None:
        params["price"] = f"between:0,{float(max_price):.2f}"

    try:
        response = requests.get(GOG_CATALOG_URL, params=params, headers=HEADERS, timeout=15)
        response.raise_for_status()
        data = response.json()
    except requests.HTTPError as error:
        status_code = getattr(getattr(error, "response", None), "status_code", None)
        if status_code in (400, 422):
            logger.info("GOG catalog rejected region/currency (%s/%s, status=%s)", norm_region, target_currency, status_code)
            return {"deals": [], "next_page": None}
        logger.warning("GOG catalog unavailable (%s)", type(error).__name__)
        raise
    except requests.RequestException as error:
        logger.warning("GOG catalog unavailable (%s)", type(error).__name__)
        raise

    products = data.get("products") or []
    total_pages = int(data.get("pages") or 0)
    results: List[Dict] = []

    for product in products:
        price_info = product.get("price") or {}
        final_money = price_info.get("finalMoney") or {}
        base_money = price_info.get("baseMoney") or {}

        raw_currency = final_money.get("currency") or base_money.get("currency")
        actual_currency = (
            str(raw_currency).strip().upper()
            if raw_currency
            else REGION_CURRENCY_MAP[norm_region]
        )
        if actual_currency != target_currency or actual_currency not in SUPPORTED_CURRENCIES:
            continue

        sale_price_minor = parse_store_price_minor(final_money.get("amount"), currency=actual_currency)
        if sale_price_minor is None:
            continue

        normal_price_minor = parse_store_price_minor(base_money.get("amount"), currency=actual_currency)
        if normal_price_minor is None or normal_price_minor < sale_price_minor:
            normal_price_minor = sale_price_minor

        savings = _parse_discount(price_info.get("discount"), sale_price_minor, normal_price_minor)

        if not (float(min_discount) <= savings <= float(max_discount)):
            continue
        if max_price_minor is not None and sale_price_minor > max_price_minor:
            continue
        if free_only and sale_price_minor != 0:
            continue

        game_title = product.get("title") or "Unknown game"
        if title and title.strip().lower() not in game_title.lower():
            continue

        slug = product.get("slug") or ""
        deal_url = product.get("storeLink") or (f"https://www.gog.com/en/game/{slug}" if slug else "https://www.gog.com")
        thumb = product.get("coverHorizontal") or product.get("coverVertical") or ""

        reviews_rating = product.get("reviewsRating")
        deal_rating = round(float(reviews_rating) / 5.0, 1) if reviews_rating else None

        results.append({
            "title": game_title,
            "platform_game_id": str(product.get("id") or ""),
            "store_id": "gog",
            "store_name": "GOG",
            "store_icon": None,
            "region": norm_region,
            "currency": actual_currency,
            "sale_price_minor": sale_price_minor,
            "normal_price_minor": normal_price_minor,
            "sale_price": minor_to_major(sale_price_minor),
            "normal_price": minor_to_major(normal_price_minor),
            "savings": round(savings, 2),
            "thumb": thumb,
            "steam_app_id": "",
            "deal_url": deal_url,
            "source": "gog",
            "steam_rating_percent": None,
            "steam_rating_text": None,
            "metacritic_score": None,
            "deal_rating": deal_rating,
        })

    next_page = page + 1 if gog_page < total_pages else None
    logger.info("Fetched %d GOG deals for page %d (%s/%s)", len(results), page, norm_region, target_currency)
    return {
        "deals": results,
        "next_page": next_page,
    }
