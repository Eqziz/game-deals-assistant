"""Unified in-house multi-store deals aggregator across all 10 gaming platforms."""

from concurrent.futures import ThreadPoolExecutor
import inspect
import logging
from typing import Callable, Dict, List, Optional
import requests

from ..money import (
    REGION_CURRENCY_MAP,
    minor_to_major,
    normalize_currency,
    normalize_region,
    to_minor_units,
)
from .epic import fetch_epic_deals
from .gog import fetch_gog_deals
from .steam import fetch_steam_deals
from .stores import (
    fetch_battlenet_deals,
    fetch_ea_deals,
    fetch_itch_deals,
    fetch_nintendo_deals,
    fetch_playstation_deals,
    fetch_ubisoft_deals,
    fetch_xbox_deals,
)

logger = logging.getLogger(__name__)

STORE_PROVIDERS = [
    {"store_id": "steam", "store_name": "Steam", "icon_url": None},
    {"store_id": "gog", "store_name": "GOG", "icon_url": None},
    {"store_id": "epic", "store_name": "Epic Games Store", "icon_url": None},
    {"store_id": "xbox", "store_name": "Xbox", "icon_url": None},
    {"store_id": "playstation", "store_name": "PlayStation Network", "icon_url": None},
    {"store_id": "nintendo", "store_name": "Nintendo Switch", "icon_url": None},
    {"store_id": "ea", "store_name": "EA", "icon_url": None},
    {"store_id": "ubisoft", "store_name": "Ubisoft Connect", "icon_url": None},
    {"store_id": "battlenet", "store_name": "Battle.net", "icon_url": None},
    {"store_id": "itch", "store_name": "itch.io", "icon_url": None},
]

ALL_STORES = [provider["store_id"] for provider in STORE_PROVIDERS]
REGION_SUPPORTED_STORES = {"steam", "epic", "gog", "xbox"}
US_ONLY_STORES = {"itch", "playstation", "nintendo", "ubisoft", "ea", "battlenet"}

_STORE_FETCHERS: Dict[str, Callable[..., Dict]] = {
    "steam": fetch_steam_deals,
    "gog": fetch_gog_deals,
    "epic": fetch_epic_deals,
    "xbox": fetch_xbox_deals,
    "playstation": fetch_playstation_deals,
    "nintendo": fetch_nintendo_deals,
    "ea": fetch_ea_deals,
    "ubisoft": fetch_ubisoft_deals,
    "battlenet": fetch_battlenet_deals,
    "itch": fetch_itch_deals,
}


def fetch_stores() -> List[Dict]:
    """Return all storefronts supported by our internal catalog API."""
    return list(STORE_PROVIDERS)


def _call_store_fetcher(
    store_name: str,
    *,
    min_discount: int,
    max_discount: int,
    title: Optional[str],
    max_price: Optional[float],
    free_only: bool,
    page: int,
    page_size: int,
    region: str,
    currency: str,
) -> Dict:
    fn = _STORE_FETCHERS[store_name]
    kwargs: Dict = {
        "min_discount": min_discount,
        "max_discount": max_discount,
        "title": title,
        "max_price": max_price,
        "free_only": free_only,
        "page": page,
        "page_size": page_size,
    }
    if store_name in REGION_SUPPORTED_STORES:
        sig = inspect.signature(fn)
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if has_var_kw or "region" in sig.parameters:
            kwargs["region"] = region
        if has_var_kw or "currency" in sig.parameters:
            kwargs["currency"] = currency
    return fn(**kwargs)


def _finalize_deals(
    deals: List[Dict],
    default_region: str,
    target_currency: str,
    free_only: bool,
) -> List[Dict]:
    out: List[Dict] = []
    for raw in deals:
        item = dict(raw)
        deal_region = str(item.get("region") or default_region).strip().upper()
        raw_currency = item.get("currency")
        if raw_currency:
            deal_currency = str(raw_currency).strip().upper()
        elif item.get("store_id") in US_ONLY_STORES:
            deal_currency = "USD"
        else:
            deal_currency = REGION_CURRENCY_MAP.get(deal_region, "")

        if deal_currency != target_currency:
            continue

        sale_minor = item.get("sale_price_minor")
        if sale_minor is None:
            raw_sale = item.get("sale_price")
            if raw_sale is None:
                continue
            try:
                sale_minor = to_minor_units(raw_sale)
            except ValueError:
                continue
        else:
            if isinstance(sale_minor, bool):
                continue
            sale_minor = int(sale_minor)

        if sale_minor is None or sale_minor < 0:
            continue
        if free_only and sale_minor != 0:
            continue

        normal_minor = item.get("normal_price_minor")
        if normal_minor is None:
            raw_normal = item.get("normal_price")
            try:
                normal_minor = to_minor_units(raw_normal) if raw_normal is not None else sale_minor
            except ValueError:
                normal_minor = sale_minor
        else:
            normal_minor = int(normal_minor)

        if normal_minor is None or normal_minor < sale_minor:
            normal_minor = sale_minor

        item["region"] = deal_region
        item["currency"] = deal_currency
        item["sale_price_minor"] = sale_minor
        item["normal_price_minor"] = normal_minor
        item["sale_price"] = minor_to_major(sale_minor)
        item["normal_price"] = minor_to_major(normal_minor)
        out.append(item)
    return out


def fetch_catalog_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    store_id: Optional[str] = None,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 60,
    region: str = "US",
    currency: Optional[str] = None,
) -> Dict:
    """Aggregate deals directly from all supported digital storefronts."""
    norm_region = normalize_region(region)
    target_currency = normalize_currency(currency, norm_region)
    selected = (store_id or "").strip().lower()

    if selected in _STORE_FETCHERS:
        if (norm_region != "US" or target_currency != "USD") and selected in US_ONLY_STORES:
            return {"deals": [], "next_page": None, "unavailable_stores": []}

        res = _call_store_fetcher(
            selected,
            min_discount=min_discount,
            max_discount=max_discount,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=page_size,
            region=norm_region,
            currency=target_currency,
        )
        deals = _finalize_deals(res.get("deals") or [], norm_region, target_currency, free_only)
        return {"deals": deals, "next_page": res.get("next_page"), "unavailable_stores": []}

    # Aggregate across primary + searched storefronts in parallel.
    # For non-US regions/currencies, query only region-supporting stores.
    if norm_region == "US" and target_currency == "USD":
        active_stores = ["steam", "gog", "epic", "xbox", "nintendo", "itch"] if not title else list(_STORE_FETCHERS.keys())
    else:
        active_stores = ["steam", "epic", "gog", "xbox"]

    per_store = max(8, page_size // len(active_stores))

    def _call(name: str) -> Dict:
        return _call_store_fetcher(
            name,
            min_discount=min_discount,
            max_discount=max_discount,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=per_store,
            region=norm_region,
            currency=target_currency,
        )

    combined_deals: List[Dict] = []
    unavailable_stores: List[str] = []
    has_next = False

    with ThreadPoolExecutor(max_workers=min(6, len(active_stores))) as pool:
        futures = {name: pool.submit(_call, name) for name in active_stores}
        for name, future in futures.items():
            try:
                res = future.result()
                combined_deals.extend(res.get("deals") or [])
                if res.get("next_page") is not None:
                    has_next = True
            except requests.RequestException as error:
                logger.warning("Store %s failed (%s)", name, type(error).__name__)
                unavailable_stores.append(name)

    if len(unavailable_stores) == len(active_stores):
        raise requests.RequestException("All catalog providers are temporarily unavailable")

    final_deals = _finalize_deals(combined_deals, norm_region, target_currency, free_only)
    final_deals.sort(key=lambda d: (-float(d.get("savings") or 0), int(d["sale_price_minor"])))

    return {
        "deals": final_deals[:page_size],
        "next_page": page + 1 if has_next else None,
        "unavailable_stores": unavailable_stores,
    }
