"""Catalog deal parsers for Xbox, PlayStation, Nintendo, itch.io, EA, Ubisoft, and Battle.net."""

import json
import logging
import re
from typing import Dict, List, Optional
from bs4 import BeautifulSoup
import requests

from ..money import (
    SUPPORTED_CURRENCIES,
    minor_to_major,
    normalize_currency,
    normalize_region,
    parse_store_price_minor,
    to_minor_units,
)

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html;q=0.9",
    "Accept-Language": "en-US,en;q=0.9",
}


def _first_not_none(*values):
    for val in values:
        if val is not None and val != "":
            return val
    return None


def _to_minor(value, currency: str = "USD") -> Optional[int]:
    return parse_store_price_minor(value, currency=currency)


def _to_float(value, currency: str = "USD") -> Optional[float]:
    return minor_to_major(parse_store_price_minor(value, currency=currency))


def _normalize_deal(
    *,
    store_id: str,
    store_name: str,
    title: str,
    platform_game_id: str,
    sale_price: Optional[float] = None,
    normal_price: Optional[float] = None,
    sale_price_minor: Optional[int] = None,
    normal_price_minor: Optional[int] = None,
    savings: Optional[float],
    deal_url: str,
    thumb: str = "",
    region: str = "US",
    currency: str = "USD",
) -> Optional[Dict]:
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)

    sale_minor = sale_price_minor if sale_price_minor is not None else to_minor_units(sale_price)
    if sale_minor is None:
        return None
    normal_minor = normal_price_minor if normal_price_minor is not None else to_minor_units(normal_price)
    if normal_minor is None or normal_minor < sale_minor:
        normal_minor = sale_minor

    if savings is None:
        savings = (
            round((1 - sale_minor / normal_minor) * 100, 2)
            if normal_minor > sale_minor >= 0
            else 0.0
        )

    return {
        "title": title.strip() or "Unknown game",
        "platform_game_id": str(platform_game_id or ""),
        "store_id": store_id,
        "store_name": store_name,
        "store_icon": None,
        "region": norm_region,
        "currency": norm_currency,
        "sale_price_minor": sale_minor,
        "normal_price_minor": normal_minor,
        "sale_price": minor_to_major(sale_minor),
        "normal_price": minor_to_major(normal_minor),
        "savings": round(max(0.0, min(100.0, float(savings))), 2),
        "thumb": thumb,
        "steam_app_id": "",
        "deal_url": deal_url,
        "source": store_id,
        "steam_rating_percent": None,
        "steam_rating_text": None,
        "metacritic_score": None,
        "deal_rating": None,
    }


def _filter_deals(
    items: List[Dict],
    min_discount: int,
    max_discount: int,
    title: Optional[str],
    max_price: Optional[float],
    free_only: bool,
) -> List[Dict]:
    q = title.strip().lower() if title else ""
    max_price_minor = to_minor_units(max_price) if max_price is not None else None
    out: List[Dict] = []
    for d in items:
        sale_minor = d.get("sale_price_minor")
        if sale_minor is None:
            continue
        if q and q not in d["title"].lower():
            continue
        if not (float(min_discount) <= float(d["savings"]) <= float(max_discount)):
            continue
        if max_price_minor is not None and int(sale_minor) > max_price_minor:
            continue
        if free_only and int(sale_minor) != 0:
            continue
        out.append(d)
    return out


# --- 1. Xbox / Microsoft Store ---
def fetch_xbox_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 40,
    region: str = "US",
    currency: Optional[str] = None,
) -> Dict:
    """Fetch Xbox Store deals via Microsoft Store Reco & DisplayCatalog APIs."""
    norm_region = normalize_region(region)
    target_currency = normalize_currency(currency, norm_region)
    skip = max(0, page) * page_size
    reco_url = "https://reco-public.rec.mp.microsoft.com/channels/Reco/V8.0/Lists/Computed/Deal"

    try:
        resp = requests.get(
            reco_url,
            params={
                "Market": norm_region,
                "Language": "en",
                "ItemTypes": "Game",
                "count": page_size,
                "skipitems": skip,
            },
            headers=HEADERS,
            timeout=15,
        )
        resp.raise_for_status()
        reco_data = resp.json()
    except requests.HTTPError as error:
        status_code = getattr(getattr(error, "response", None), "status_code", None)
        if status_code in (400, 422):
            logger.info("Xbox Reco rejected market %s (status=%s)", norm_region, status_code)
            return {"deals": [], "next_page": None}
        raise

    product_ids = [item["Id"] for item in (reco_data.get("Items") or []) if item.get("Id")]
    if not product_ids:
        return {"deals": [], "next_page": None}

    try:
        cat_resp = requests.get(
            "https://displaycatalog.mp.microsoft.com/v7.0/products",
            params={"bigIds": ",".join(product_ids[:20]), "market": norm_region, "languages": "en-us"},
            headers=HEADERS,
            timeout=15,
        )
        cat_resp.raise_for_status()
        products = cat_resp.json().get("Products") or []
    except requests.HTTPError as error:
        status_code = getattr(getattr(error, "response", None), "status_code", None)
        if status_code in (400, 422):
            logger.info("Xbox DisplayCatalog rejected market %s (status=%s)", norm_region, status_code)
            return {"deals": [], "next_page": None}
        raise

    parsed: List[Dict] = []
    locale_path = "en-US" if norm_region == "US" else f"en-{norm_region}"
    for prod in products:
        pid = prod.get("ProductId") or ""
        loc = (prod.get("LocalizedProperties") or [{}])[0]
        game_title = loc.get("ProductTitle") or "Unknown game"
        images = loc.get("Images") or []
        thumb = next(
            ("https:" + img["Uri"] if str(img["Uri"]).startswith("//") else img["Uri"]
             for img in images if img.get("ImagePurpose") in ("TitledHeroArt", "BoxArt", "Poster") and img.get("Uri")),
            "",
        )
        skus = prod.get("DisplaySkuAvailabilities") or []
        avail = (skus[0].get("Availabilities") or [{}])[0] if skus else {}
        price_obj = ((avail.get("OrderManagementData") or {}).get("Price")) or {}

        raw_currency = price_obj.get("CurrencyCode")
        if raw_currency:
            price_currency = str(raw_currency).strip().upper()
        elif norm_region == "US":
            price_currency = "USD"
        else:
            continue

        if price_currency != target_currency or price_currency not in SUPPORTED_CURRENCIES:
            continue

        sale_minor = _to_minor(price_obj.get("ListPrice"), currency=price_currency)
        normal_minor = _to_minor(price_obj.get("MSRP"), currency=price_currency)
        if sale_minor is None:
            continue
        if normal_minor is None or normal_minor <= 0:
            normal_minor = sale_minor

        deal = _normalize_deal(
            store_id="xbox",
            store_name="Xbox",
            title=game_title,
            platform_game_id=pid,
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=None,
            deal_url=f"https://www.xbox.com/{locale_path}/games/store/x/{pid}",
            thumb=thumb,
            region=norm_region,
            currency=price_currency,
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    total = int((reco_data.get("PagingInfo") or {}).get("TotalItems") or 0)
    next_page = page + 1 if (skip + len(product_ids)) < total else None
    return {"deals": filtered, "next_page": next_page}


# --- 2. itch.io ---
def fetch_itch_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 36,
) -> Dict:
    """Parse discounted and free games from itch.io/games/on-sale."""
    itch_page = max(0, page) + 1
    url = "https://itch.io/games/free" if free_only else "https://itch.io/games/on-sale"
    params: Dict[str, str | int] = {"page": itch_page}
    if title:
        params["q"] = title.strip()

    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    cells = soup.select(".game_cell")

    parsed: List[Dict] = []
    for cell in cells:
        gid = str(cell.get("data-game_id") or "").strip()
        title_el = cell.select_one("a.title.game_link") or cell.select_one("a.game_link")
        if not title_el:
            continue
        game_title = title_el.get_text(strip=True)
        deal_url = title_el.get("href") or "https://itch.io/games/on-sale"
        img_el = cell.select_one(".game_thumb img")
        thumb = (img_el.get("data-lazy_src") or img_el.get("src") or "") if img_el else ""

        sale_el = cell.select_one(".price_value")
        orig_el = cell.select_one(".price_original")
        tag_el = cell.select_one(".sale_tag")

        sale_minor = _to_minor(sale_el.get_text(strip=True), "USD") if sale_el else (0 if free_only else None)
        if sale_minor is None:
            continue
        normal_minor = _to_minor(orig_el.get_text(strip=True), "USD") if orig_el else sale_minor
        if normal_minor is None:
            normal_minor = sale_minor

        savings = None
        if tag_el:
            m = re.search(r"(\d+)", tag_el.get_text(strip=True))
            if m:
                savings = float(m.group(1))
        if savings is None and normal_minor == sale_minor and tag_el:
            savings = 0.0

        deal = _normalize_deal(
            store_id="itch",
            store_name="itch.io",
            title=game_title,
            platform_game_id=gid,
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=savings,
            deal_url=deal_url,
            thumb=thumb,
            region="US",
            currency="USD",
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    has_next = soup.select_one("a.next_page") is not None
    return {"deals": filtered[:page_size], "next_page": page + 1 if has_next else None}


# --- 3. PlayStation Store ---
def fetch_playstation_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 24,
) -> Dict:
    """Parse discounted games from PlayStation Store Next.js category payload."""
    ps_page = max(0, page) + 1
    url = f"https://store.playstation.com/en-us/category/3f772501-f6f8-49b7-abac-874a88ca4897/{ps_page}"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    next_script = soup.select_one("script#__NEXT_DATA__")

    parsed: List[Dict] = []
    if next_script and next_script.string:
        try:
            data = json.loads(next_script.string)
            apollo = (data.get("props") or {}).get("apolloState") or {}
            for key, val in apollo.items():
                if not isinstance(val, dict) or val.get("__typename") != "Product":
                    continue
                pid = str(val.get("id") or "")
                game_title = val.get("name") or ""
                if not (pid and game_title):
                    continue
                price_ref = (val.get("price") or {}).get("__ref")
                price_obj = apollo.get(price_ref, {}) if price_ref else (val.get("price") or {})
                sale_minor = _to_minor(price_obj.get("discountedPrice"), "USD")
                normal_minor = _to_minor(price_obj.get("basePrice"), "USD")
                if sale_minor is None:
                    continue
                if normal_minor is None:
                    normal_minor = sale_minor
                media = val.get("media") or []
                thumb = ""
                if media and isinstance(media[0], dict):
                    ref = media[0].get("__ref")
                    thumb = (apollo.get(ref, {}) if ref else media[0]).get("url") or ""
                deal = _normalize_deal(
                    store_id="playstation",
                    store_name="PlayStation Network",
                    title=game_title,
                    platform_game_id=pid,
                    sale_price_minor=sale_minor,
                    normal_price_minor=normal_minor,
                    savings=None,
                    deal_url=f"https://store.playstation.com/en-us/product/{pid}",
                    thumb=thumb,
                    region="US",
                    currency="USD",
                )
                if deal:
                    parsed.append(deal)
        except ValueError:
            pass

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    next_page = page + 1 if len(parsed) >= 20 else None
    return {"deals": filtered[:page_size], "next_page": next_page}


# --- 4. Nintendo eShop ---
def fetch_nintendo_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 40,
) -> Dict:
    """Fetch discounted Nintendo Switch games via Nintendo US public Algolia catalog."""
    algolia_url = "https://u3b6gr4ua3-dsn.algolia.net/1/indexes/store_game_en_us_price_asc/query"
    algolia_headers = {
        **HEADERS,
        "X-Algolia-Application-Id": "U3B6GR4UA3",
        "X-Algolia-API-Key": "a29c6927638bfd8cee23993e51e721c9",
    }
    filters = ["topLevelCategoryCode:GAMES", "hasPriceDrop:true"]
    if free_only:
        filters = ["topLevelCategoryCode:GAMES", "priceRange:\"Free\""]
    elif max_price is not None:
        filters.append(f"salePrice <= {float(max_price):.2f}")

    resp = requests.post(
        algolia_url,
        json={
            "query": title.strip() if title else "",
            "hitsPerPage": min(max(1, page_size), 50),
            "page": max(0, page),
            "facetFilters": filters if not max_price else None,
            "filters": " AND ".join(filters) if max_price else None,
        },
        headers=algolia_headers,
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()

    parsed: List[Dict] = []
    for hit in data.get("hits") or []:
        game_title = hit.get("title") or ""
        nsuid = str(hit.get("nsuid") or hit.get("objectID") or "")
        raw_sale = _first_not_none(hit.get("salePrice"), hit.get("msrp"))
        sale_minor = _to_minor(raw_sale, "USD")
        normal_minor = _to_minor(hit.get("msrp"), "USD")
        if sale_minor is None or not game_title:
            continue
        if normal_minor is None:
            normal_minor = sale_minor
        slug = hit.get("url") or f"/us/store/products/{nsuid}/"
        deal_url = slug if slug.startswith("http") else f"https://www.nintendo.com{slug}"
        thumb = hit.get("productImage") or hit.get("boxart") or ""
        if thumb and not thumb.startswith("http"):
            thumb = f"https://assets.nintendo.com/image/upload/{thumb.lstrip('/')}"
        deal = _normalize_deal(
            store_id="nintendo",
            store_name="Nintendo Switch",
            title=game_title,
            platform_game_id=nsuid,
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=None,
            deal_url=deal_url,
            thumb=thumb,
            region="US",
            currency="USD",
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    nb_pages = int(data.get("nbPages") or 0)
    next_page = page + 1 if (page + 1) < nb_pages else None
    return {"deals": filtered, "next_page": next_page}


# --- 5. Ubisoft Store ---
def fetch_ubisoft_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 36,
) -> Dict:
    """Parse discounted PC games from Ubisoft Store."""
    start = max(0, page) * page_size
    params: Dict[str, str | int] = {"start": start, "sz": page_size}
    if title:
        params["q"] = title.strip()
    url = "https://store.ubisoft.com/us/search" if title else "https://store.ubisoft.com/us/deals"
    resp = requests.get(url, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    parsed: List[Dict] = []
    for tile in soup.select(".product-tile, [data-pid]"):
        pid = str(tile.get("data-pid") or "").strip()
        link = tile.select_one("a.thumb-link, a.name-link, a[href]")
        name_el = tile.select_one(".product-name, .prod-title, h3, h2")
        sale_el = tile.select_one(".price-sales, .standard-price")
        orig_el = tile.select_one(".price-standard, .list-price")
        if not name_el:
            continue
        sale_minor = _to_minor(sale_el.get_text(strip=True), "USD") if sale_el else None
        if sale_minor is None:
            continue
        normal_minor = _to_minor(orig_el.get_text(strip=True), "USD") if orig_el else sale_minor
        if normal_minor is None:
            normal_minor = sale_minor
        href = link.get("href") if link else ""
        deal_url = href if href.startswith("http") else f"https://store.ubisoft.com{href}"
        img = tile.select_one("img")
        thumb = (img.get("data-src") or img.get("src") or "") if img else ""
        deal = _normalize_deal(
            store_id="ubisoft",
            store_name="Ubisoft Connect",
            title=name_el.get_text(strip=True),
            platform_game_id=pid or name_el.get_text(strip=True).lower(),
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=None,
            deal_url=deal_url or "https://store.ubisoft.com/us/deals",
            thumb=thumb,
            region="US",
            currency="USD",
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    next_page = page + 1 if len(parsed) >= page_size else None
    return {"deals": filtered, "next_page": next_page}


# --- 6. EA Store ---
def fetch_ea_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 40,
) -> Dict:
    """Parse discounted EA PC games from EA Store / Origin catalog."""
    resp = requests.get("https://www.ea.com/sales/deals", headers=HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    parsed: List[Dict] = []
    for card in soup.select("ea-tile, [data-offer-id], .ea-tile"):
        offer_id = str(card.get("data-offer-id") or card.get("offer-id") or "").strip()
        title_el = card.select_one("[slot='title'], h3, .ea-tile__title")
        link_el = card.select_one("a[href]")
        sale_el = card.select_one("[slot='price'], .sale-price")
        orig_el = card.select_one("[slot='original-price'], .original-price")
        if not title_el:
            continue
        sale_minor = _to_minor(sale_el.get_text(strip=True), "USD") if sale_el else None
        if sale_minor is None:
            continue
        normal_minor = _to_minor(orig_el.get_text(strip=True), "USD") if orig_el else sale_minor
        if normal_minor is None:
            normal_minor = sale_minor
        href = link_el.get("href") if link_el else ""
        deal_url = href if href.startswith("http") else f"https://www.ea.com{href}"
        img_el = card.select_one("img")
        thumb = (img_el.get("src") or "") if img_el else ""
        deal = _normalize_deal(
            store_id="ea",
            store_name="EA",
            title=title_el.get_text(strip=True),
            platform_game_id=offer_id or title_el.get_text(strip=True).lower(),
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=None,
            deal_url=deal_url or "https://www.ea.com/sales/deals",
            thumb=thumb,
            region="US",
            currency="USD",
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    start = max(0, page) * page_size
    end = start + page_size
    return {"deals": filtered[start:end], "next_page": page + 1 if end < len(filtered) else None}


# --- 7. Battle.net Shop ---
def fetch_battlenet_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 40,
) -> Dict:
    """Parse discounted Blizzard / Battle.net games from Battle.net Shop."""
    resp = requests.get("https://us.shop.battle.net/api/browsing/family/all/products", headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    products = data if isinstance(data, list) else (data.get("products") or data.get("items") or [])
    parsed: List[Dict] = []
    for item in products:
        if not isinstance(item, dict):
            continue
        game_title = str(item.get("title") or item.get("name") or "").strip()
        pid = str(item.get("id") or item.get("slug") or "").strip()
        price_obj = item.get("price") if isinstance(item.get("price"), dict) else {}
        raw_sale = _first_not_none(price_obj.get("discountPrice"), price_obj.get("current"), item.get("salePrice"))
        raw_normal = _first_not_none(price_obj.get("fullPrice"), price_obj.get("regular"), item.get("normalPrice"))
        sale_minor = _to_minor(raw_sale, "USD")
        normal_minor = _to_minor(raw_normal, "USD")
        if not game_title or sale_minor is None:
            continue
        if normal_minor is None:
            normal_minor = sale_minor
        slug = item.get("slug") or pid
        deal = _normalize_deal(
            store_id="battlenet",
            store_name="Battle.net",
            title=game_title,
            platform_game_id=pid,
            sale_price_minor=sale_minor,
            normal_price_minor=normal_minor,
            savings=None,
            deal_url=f"https://us.shop.battle.net/en-us/product/{slug}",
            thumb=str(item.get("image") or item.get("thumbnail") or ""),
            region="US",
            currency="USD",
        )
        if deal:
            parsed.append(deal)

    filtered = _filter_deals(parsed, min_discount, max_discount, title, max_price, free_only)
    start = max(0, page) * page_size
    end = start + page_size
    return {"deals": filtered[start:end], "next_page": page + 1 if end < len(filtered) else None}
