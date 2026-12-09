import logging
import os
import math
import re
from typing import Dict, List, Optional
from bs4 import BeautifulSoup
import requests

logger = logging.getLogger(__name__)

STEAM_SEARCH_URL = "https://store.steampowered.com/search/results/"
STEAM_OWNED_GAMES_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
STEAM_RESULTS_PER_PAGE = 50


class SteamConfigurationError(RuntimeError):
    """Steam account synchronization is disabled."""


class PrivateSteamLibrary(ValueError):
    """Steam did not disclose the user's game list."""


def parse_price(txt: str) -> Optional[float]:
    """Parse a USD storefront amount without treating missing prices as free."""
    price = txt.strip().lower()
    if price in {"free", "free to play"}:
        return 0.0
    amount = re.fullmatch(r"(?:usd\s*)?\$?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)(?:\s*usd)?", price)
    if not amount:
        return None
    return float(amount.group(1).replace(",", ""))


def _search_rows(params, start, count):
    """Steam rounds small result windows. Slice deterministic 50-row pages locally."""
    stop = start + count
    rows = []
    for offset in range(start - start % STEAM_RESULTS_PER_PAGE, stop, STEAM_RESULTS_PER_PAGE):
        response = requests.get(
            STEAM_SEARCH_URL, params={
                **params, "infinite": 1, "count": STEAM_RESULTS_PER_PAGE,
                "page": offset // STEAM_RESULTS_PER_PAGE + 1,
            }, headers=HEADERS, timeout=15,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or not data.get("success") or data.get("start") != offset:
            raise requests.RequestException("Invalid Steam search response")
        total = data.get("total_count")
        if not isinstance(total, int) or not isinstance(data.get("results_html"), str):
            raise requests.RequestException("Invalid Steam search results")
        page_rows = BeautifulSoup(data["results_html"], "html.parser").select("a.search_result_row")
        rows.extend(page_rows[max(0, start - offset):stop - offset])
        if offset + STEAM_RESULTS_PER_PAGE >= total:
            return rows, stop < total
    return rows, stop < total


def fetch_steam_deals(
    min_discount: int = 10,
    max_discount: int = 100,
    title: Optional[str] = None,
    max_price: Optional[float] = None,
    free_only: bool = False,
    page: int = 0,
    page_size: int = 60,
    cc: str = "us",
    language: str = "english",
) -> Dict:
    """
    Fetch deals directly from Steam Store Search with full catalog pagination.
    Supports 60 games per page across all Steam specials.
    """
    start = max(0, page) * page_size
    params = {
        "specials": "1",
        "cc": cc,
        "l": language,
    }

    if title:
        params["term"] = title.strip()

    if free_only:
        params["maxprice"] = "free"
    elif max_price is not None:
        params["maxprice"] = str(math.ceil(max_price))

    rows, has_more = _search_rows(params, start, page_size)

    results: List[Dict] = []

    for row in rows:
        title_el = row.select_one(".title")
        discount_el = row.select_one(".discount_pct")
        price_orig_el = row.select_one(".discount_original_price")
        price_final_el = row.select_one(".discount_final_price")
        img_el = row.select_one(".search_capsule img")
        raw_appid = row.get("data-ds-appid") or ""
        href = row.get("href") or ""

        game_title = title_el.text.strip() if title_el else "Unknown game"

        # Filter by title if user specified
        if title and title.lower() not in game_title.lower():
            continue

        discount_text = discount_el.text.strip() if discount_el else ""
        m_disc = re.search(r"(\d+)", discount_text)
        discount = int(m_disc.group(1)) if m_disc else 0

        orig_price = parse_price(price_orig_el.text if price_orig_el else "")
        sale_price = parse_price(price_final_el.text if price_final_el else "")

        if sale_price is None:
            continue
        if orig_price is None:
            orig_price = sale_price
        if discount == 0 and orig_price > sale_price >= 0:
            discount = int(round((1 - sale_price / orig_price) * 100))

        if not (min_discount <= discount <= max_discount):
            continue

        if max_price is not None and sale_price > float(max_price):
            continue

        if free_only and sale_price != 0:
            continue

        # Extract primary appid
        appid = raw_appid.split(",")[0].strip() if raw_appid else ""

        # High quality thumbnail fallback
        thumb = img_el.get("src") if img_el else ""
        if not thumb and appid:
            thumb = f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/capsule_231x87.jpg"

        # Rating info
        steam_rating_text = None
        steam_rating_percent = None
        review_el = row.select_one(".search_review_summary")
        if review_el:
            tooltip = review_el.get("data-tooltip-html") or ""
            if tooltip:
                parts = tooltip.split("<br>")
                steam_rating_text = parts[0].strip() if parts else None
                m_rev = re.search(r"(\d+)%", tooltip)
                if m_rev:
                    steam_rating_percent = int(m_rev.group(1))

        clean_url = href.split("?")[0] if href else f"https://store.steampowered.com/app/{appid}"

        results.append({
            "title": game_title,
            "platform_game_id": str(appid),
            "store_id": "steam",
            "store_name": "Steam",
            "store_icon": None,
            "sale_price": sale_price,
            "normal_price": orig_price if orig_price > 0 else sale_price,
            "savings": discount,
            "thumb": thumb,
            "steam_app_id": str(appid),
            "deal_url": clean_url,
            "source": "steam",
            "steam_rating_percent": steam_rating_percent,
            "steam_rating_text": steam_rating_text,
            "metacritic_score": None,
            "deal_rating": None,
        })

    next_page = page + 1 if has_more else None

    logger.info(f"Fetched {len(results)} Steam Store deals for page {page}")
    return {
        "deals": results,
        "next_page": next_page,
    }


def _parse_steam_games_html(html_text: str) -> List[Dict]:
    """Parse owned games from Steam's gameslist_config JSON embedded in profile HTML."""
    import json

    soup = BeautifulSoup(html_text, "html.parser")
    config_el = soup.select_one("#gameslist_config[data-profile-gameslist]")
    if config_el is None:
        raise PrivateSteamLibrary()
    try:
        payload = json.loads(config_el["data-profile-gameslist"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PrivateSteamLibrary() from exc

    raw_games = payload.get("rgGames")
    if not isinstance(raw_games, list):
        raise PrivateSteamLibrary()

    result: List[Dict] = []
    for g in raw_games:
        appid = str(g.get("appid") or "").strip()
        if not appid:
            continue
        playtime = g.get("playtime_forever")
        if playtime is None and g.get("hours_forever") is not None:
            try:
                playtime = int(round(float(str(g["hours_forever"]).replace(",", "")) * 60))
            except ValueError:
                playtime = 0
        result.append({
            "platform": "steam",
            "platform_game_id": appid,
            "title": str(g.get("name") or appid).strip(),
            "playtime_minutes": max(0, int(playtime or 0)),
        })
    return result


def _fetch_owned_steam_games_public(steam_id: str) -> List[Dict]:
    """Fallback for public Steam profiles when STEAM_API_KEY is missing or unavailable."""
    import xml.etree.ElementTree as ET

    url = f"https://steamcommunity.com/profiles/{steam_id}/games"
    try:
        r = requests.get(
            url,
            params={"tab": "all", "xml": "1"},
            headers=HEADERS,
            timeout=25,
        )
        r.raise_for_status()
    except requests.RequestException as e:
        logger.warning(
            "Steam community XML games request failed (%s, status=%s)",
            type(e).__name__,
            getattr(getattr(e, "response", None), "status_code", None),
        )
        raise

    body = r.text.lstrip()
    head_upper = body[:1024].upper()
    if "<!ENTITY" in head_upper:
        raise requests.RequestException("Unexpected XML entity declaration in Steam response")

    # Steam may return an HTML page (e.g. gameslist_config or privacy notice) instead of XML.
    if "<!DOCTYPE HTML" in head_upper or "<HTML" in head_upper:
        return _parse_steam_games_html(body)

    if "<!DOCTYPE" in head_upper:
        raise requests.RequestException("Unexpected XML doctype in Steam response")

    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise PrivateSteamLibrary() from e

    if root.tag == "response" and root.find("error") is not None:
        raise PrivateSteamLibrary()
    privacy = (root.findtext("privacyState") or "").strip().lower()
    if privacy and privacy != "public":
        raise PrivateSteamLibrary()
    games_el = root.find("games")
    if games_el is None:
        raise PrivateSteamLibrary()

    result: List[Dict] = []
    for game_el in games_el.findall("game"):
        appid = (game_el.findtext("appID") or "").strip()
        if not appid:
            continue
        name = (game_el.findtext("name") or appid).strip()
        hours_raw = (game_el.findtext("hoursOnRecord") or "0").replace(",", "").strip()
        try:
            minutes = max(0, int(round(float(hours_raw) * 60)))
        except ValueError:
            minutes = 0
        result.append({
            "platform": "steam",
            "platform_game_id": appid,
            "title": name,
            "playtime_minutes": minutes,
        })
    return result


def fetch_owned_steam_games(steam_id: str, api_key: Optional[str] = None) -> List[Dict]:
    """Fetch owned games from Steam Web API, falling back to public profile feeds."""
    api_key = api_key if api_key is not None else os.getenv("STEAM_API_KEY")

    if not api_key:
        return _fetch_owned_steam_games_public(steam_id)

    params = {
        "key": api_key,
        "steamid": steam_id,
        "format": "json",
        "include_appinfo": 1,
        "include_played_free_games": 1,
    }

    try:
        r = requests.get(STEAM_OWNED_GAMES_URL, params=params, headers=HEADERS, timeout=25)
        r.raise_for_status()
    except requests.RequestException as e:
        logger.warning(
            "Steam Web API games request failed (%s, status=%s), trying public profile fallback",
            type(e).__name__,
            getattr(getattr(e, "response", None), "status_code", None),
        )
        return _fetch_owned_steam_games_public(steam_id)

    response_data = r.json()
    library = response_data.get("response")
    if not isinstance(library, dict) or "game_count" not in library:
        raise PrivateSteamLibrary()
    games = library.get("games", [])

    result = [
        {
            "platform": "steam",
            "platform_game_id": str(g.get("appid")),
            "title": g.get("name") or "",
            "playtime_minutes": int(g.get("playtime_forever") or 0),
        }
        for g in games
    ]

    logger.info(f"Fetched {len(result)} owned games from Steam")
    return result
