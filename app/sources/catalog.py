"""Unified in-house multi-store deals aggregator across all 10 gaming platforms."""

from concurrent.futures import ThreadPoolExecutor
import logging
from typing import Callable, Dict, List, Optional
import requests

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


def fetch_catalog_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    store_id: Optional[str] = None,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 60,
) -> Dict:
    """Aggregate deals directly from all supported digital storefronts."""
    selected = (store_id or "").strip().lower()

    if selected in _STORE_FETCHERS:
        res = _STORE_FETCHERS[selected](
            min_discount=min_discount,
            max_discount=max_discount,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=page_size,
        )
        return {"deals": res["deals"], "next_page": res["next_page"], "unavailable_stores": []}

    # Aggregate across primary + searched storefronts in parallel.
    # For broad browsing, query the fastest reliable catalogs + any searchable stores.
    active_stores = ["steam", "gog", "epic", "xbox", "nintendo", "itch"] if not title else list(_STORE_FETCHERS.keys())
    per_store = max(8, page_size // len(active_stores))

    def _call(name: str) -> Dict:
        return _STORE_FETCHERS[name](
            min_discount=min_discount,
            max_discount=max_discount,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=per_store,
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

    combined_deals.sort(key=lambda d: (-float(d.get("savings") or 0), float(d.get("sale_price") or 0)))

    return {
        "deals": combined_deals[:page_size],
        "next_page": page + 1 if has_next else None,
        "unavailable_stores": unavailable_stores,
    }
