"""Multi-platform owned games fetchers for verified gaming profiles."""

import logging
from typing import Dict, List
import httpx
import requests

from .steam import PrivateSteamLibrary, SteamConfigurationError, fetch_owned_steam_games

logger = logging.getLogger(__name__)


class PlatformLibraryError(Exception):
    """Base error for platform library synchronization."""
    code = "unavailable"


class PlatformAuthExpiredError(PlatformLibraryError):
    """OAuth credentials were revoked, missing, or expired without refresh capability."""
    code = "auth_expired"


class PlatformPrivacyError(PlatformLibraryError):
    """Platform profile or game library visibility is private."""
    code = "privacy"


class PlatformUnavailableError(PlatformLibraryError):
    """Upstream gaming platform service failed or timed out."""
    code = "unavailable"


SYNCABLE_PLATFORMS = (
    "steam",
    "gog",
    "epic",
    "xbox",
    "battlenet",
    "itch",
    "ea",
    "ubisoft",
    "playstation",
    "nintendo",
)


def _require_token(account: Dict) -> str:
    token = account.get("access_token")
    if not token:
        raise PlatformAuthExpiredError("Reconnect platform account to authorize library sync.")
    return token


def _handle_http_status(response: httpx.Response) -> None:
    if response.status_code in (401, 403):
        raise PlatformAuthExpiredError("Platform token rejected.")
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise PlatformUnavailableError("Platform endpoint returned an error.") from exc


def fetch_steam_library(account: Dict) -> List[Dict]:
    steam_id = account["platform_user_id"]
    try:
        return fetch_owned_steam_games(steam_id)
    except PrivateSteamLibrary as exc:
        raise PlatformPrivacyError("Steam library is private.") from exc
    except (SteamConfigurationError, requests.RequestException) as exc:
        raise PlatformUnavailableError("Steam library is temporarily unavailable.") from exc


def _fetch_gog_public_profile(username: str) -> List[Dict]:
    """Fetch public GOG game library when profile is connected by username without OAuth."""
    games: List[Dict] = []
    headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}
    try:
        with httpx.Client(timeout=15) as client:
            for page in range(1, 25):
                resp = client.get(
                    f"https://www.gog.com/u/{username}/games/stats",
                    params={"sort": "recent_playtime", "order": "desc", "page": page},
                    headers=headers,
                )
                if resp.status_code in (401, 403, 404):
                    return games
                resp.raise_for_status()
                data = resp.json()
                items = (data.get("_embedded") or {}).get("items") or []
                if not items:
                    break
                for entry in items:
                    game = entry.get("game") or {}
                    gid = str(game.get("id") or "").strip()
                    title = str(game.get("title") or "").strip()
                    stats = entry.get("stats") or {}
                    playtime = 0
                    if isinstance(stats, dict):
                        for stat_val in stats.values():
                            if isinstance(stat_val, dict) and stat_val.get("playtime") is not None:
                                playtime = max(playtime, int(stat_val.get("playtime") or 0))
                    if gid and title:
                        games.append({
                            "platform": "gog",
                            "platform_game_id": gid,
                            "title": title,
                            "playtime_minutes": playtime,
                        })
                total_pages = int(data.get("pages") or 1)
                if page >= total_pages:
                    break
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("GOG service unreachable.") from exc
    return games


def fetch_gog_library(account: Dict) -> List[Dict]:
    token = account.get("access_token")
    if not token:
        return _fetch_gog_public_profile(account["platform_user_id"])
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []
    page = 1
    max_pages = 50

    try:
        with httpx.Client(timeout=20) as client:
            while page <= max_pages:
                resp = client.get(
                    "https://embed.gog.com/account/getFilteredProducts",
                    params={"mediaType": 1, "page": page},
                    headers=headers,
                )
                _handle_http_status(resp)
                data = resp.json()
                for item in data.get("products") or []:
                    gid = str(item.get("id") or "").strip()
                    title = str(item.get("title") or "").strip()
                    if gid and title:
                        games.append({
                            "platform": "gog",
                            "platform_game_id": gid,
                            "title": title,
                            "playtime_minutes": 0,
                        })
                total_pages = int(data.get("totalPages") or 1)
                if page >= total_pages:
                    break
                page += 1
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("GOG service unreachable.") from exc

    return games


def fetch_epic_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []
    cursor = None

    try:
        with httpx.Client(timeout=20) as client:
            for _ in range(50):
                params: Dict[str, str] = {"includeMetadata": "true"}
                if cursor:
                    params["cursor"] = cursor
                resp = client.get(
                    "https://library-service.live.use1a.on.epicgames.com/library/api/public/items",
                    params=params,
                    headers=headers,
                )
                _handle_http_status(resp)
                data = resp.json()
                for record in data.get("records") or []:
                    gid = str(record.get("catalogItemId") or record.get("appName") or "").strip()
                    metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
                    title = str(
                        metadata.get("title")
                        or metadata.get("description")
                        or record.get("sandboxName")
                        or record.get("appName")
                        or ""
                    ).strip()
                    if not gid or not title:
                        continue
                    games.append({
                        "platform": "epic",
                        "platform_game_id": gid,
                        "title": title,
                        "playtime_minutes": int(record.get("playtimeMinutes") or 0),
                    })
                cursor = (data.get("responseMetadata") or {}).get("nextCursor")
                if not cursor:
                    break
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("Epic Games service unreachable.") from exc

    return games


def fetch_xbox_library(account: Dict) -> List[Dict]:
    msa_token = _require_token(account)
    try:
        with httpx.Client(timeout=20) as client:
            xbl_resp = client.post(
                "https://user.auth.xboxlive.com/user/authenticate",
                json={
                    "Properties": {
                        "AuthMethod": "RPS",
                        "SiteName": "user.auth.xboxlive.com",
                        "RpsTicket": f"d={msa_token}",
                    },
                    "RelyingParty": "http://auth.xboxlive.com",
                    "TokenType": "JWT",
                },
                headers={"Accept": "application/json"},
            )
            _handle_http_status(xbl_resp)
            xbl_data = xbl_resp.json()
            xbl_token = xbl_data.get("Token")
            uhs = ((xbl_data.get("DisplayClaims") or {}).get("xui") or [{}])[0].get("uhs")
            if not (xbl_token and uhs):
                raise PlatformAuthExpiredError("Xbox Live authentication failed.")

            xsts_resp = client.post(
                "https://xsts.auth.xboxlive.com/xsts/authorize",
                json={
                    "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl_token]},
                    "RelyingParty": "http://xboxlive.com",
                    "TokenType": "JWT",
                },
                headers={"Accept": "application/json"},
            )
            _handle_http_status(xsts_resp)
            xsts_data = xsts_resp.json()
            xsts_token = xsts_data.get("Token")
            xui_claim = ((xsts_data.get("DisplayClaims") or {}).get("xui") or [{}])[0]
            xuid = xui_claim.get("xid") or account["platform_user_id"]
            if not (xsts_token and xuid):
                raise PlatformPrivacyError("Xbox profile games are hidden.")

            titles_resp = client.get(
                f"https://titlehub.xboxlive.com/users/xuid({xuid})/titles/titlehistory/decoration/stats",
                headers={
                    "Authorization": f"XBL3.0 x={uhs};{xsts_token}",
                    "x-xbl-contract-version": "2",
                    "Accept-Language": "en-US",
                    "Accept": "application/json",
                },
            )
            _handle_http_status(titles_resp)
            titles = titles_resp.json().get("titles") or []
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("Xbox Live service unreachable.") from exc

    games: List[Dict] = []
    for item in titles:
        tid = str(item.get("titleId") or "").strip()
        title = str(item.get("name") or "").strip()
        if not tid or not title:
            continue
        minutes = int((item.get("stats") or {}).get("minutesPlayed") or item.get("minutesPlayed") or 0)
        games.append({
            "platform": "xbox",
            "platform_game_id": tid,
            "title": title,
            "playtime_minutes": max(0, minutes),
        })
    return games


def fetch_itch_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []
    page = 1

    try:
        with httpx.Client(timeout=20) as client:
            while page <= 50:
                resp = client.get(
                    "https://itch.io/api/1/jwt/me/owned-keys",
                    params={"page": page},
                    headers=headers,
                )
                _handle_http_status(resp)
                data = resp.json()
                owned_keys = data.get("owned_keys") or []
                if not owned_keys:
                    break
                for entry in owned_keys:
                    game = entry.get("game") or {}
                    gid = str(game.get("id") or "").strip()
                    title = str(game.get("title") or "").strip()
                    if gid and title:
                        games.append({
                            "platform": "itch",
                            "platform_game_id": gid,
                            "title": title,
                            "playtime_minutes": 0,
                        })
                per_page = int(data.get("per_page") or 50)
                if len(owned_keys) < per_page:
                    break
                page += 1
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("itch.io service unreachable.") from exc

    return games


def fetch_battlenet_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get("https://us.api.blizzard.com/account/user", headers=headers)
            _handle_http_status(resp)
            data = resp.json()
            for entry in data.get("games") or data.get("accounts") or []:
                gid = str(entry.get("id") or entry.get("game_id") or entry.get("program") or "").strip()
                title = str(entry.get("name") or entry.get("title") or entry.get("display_name") or "").strip()
                if gid and title:
                    games.append({
                        "platform": "battlenet",
                        "platform_game_id": gid,
                        "title": title,
                        "playtime_minutes": int(entry.get("playtime_minutes") or 0),
                    })
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("Battle.net service unreachable.") from exc

    return games


def fetch_ea_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://api1.origin.com/ecommerce2/consolidatedentitlements/me",
                params={"machine_hash": "1"},
                headers=headers,
            )
            _handle_http_status(resp)
            data = resp.json()
            for item in data.get("entitlements") or []:
                gid = str(item.get("offerId") or item.get("entitlementId") or "").strip()
                title = str(item.get("offerPath") or item.get("entitlementTag") or "").strip()
                if gid and title:
                    games.append({
                        "platform": "ea",
                        "platform_game_id": gid,
                        "title": title.strip("/").replace("-", " ").title(),
                        "playtime_minutes": 0,
                    })
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("EA service unreachable.") from exc

    return games


def fetch_ubisoft_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://public-ubiservices.ubi.com/v1/profiles/me/games",
                headers=headers,
            )
            _handle_http_status(resp)
            data = resp.json()
            for item in data.get("games") or data.get("items") or []:
                gid = str(item.get("spaceId") or item.get("applicationId") or item.get("id") or "").strip()
                title = str(item.get("name") or item.get("title") or "").strip()
                if gid and title:
                    games.append({
                        "platform": "ubisoft",
                        "platform_game_id": gid,
                        "title": title,
                        "playtime_minutes": int(item.get("playtimeMinutes") or 0),
                    })
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("Ubisoft service unreachable.") from exc

    return games


def fetch_playstation_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []
    offset = 0

    try:
        with httpx.Client(timeout=20) as client:
            for _ in range(25):
                resp = client.get(
                    "https://m.np.playstation.com/api/gamelist/v2/users/me/titles",
                    params={"limit": 100, "offset": offset},
                    headers=headers,
                )
                _handle_http_status(resp)
                data = resp.json()
                titles = data.get("titles") or []
                for item in titles:
                    gid = str(item.get("titleId") or "").strip()
                    title = str(item.get("name") or "").strip()
                    if gid and title:
                        games.append({
                            "platform": "playstation",
                            "platform_game_id": gid,
                            "title": title,
                            "playtime_minutes": int(item.get("playDurationMinutes") or 0),
                        })
                next_offset = data.get("nextOffset")
                if not next_offset or not titles:
                    break
                offset = int(next_offset)
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("PlayStation service unreachable.") from exc

    return games


def fetch_nintendo_library(account: Dict) -> List[Dict]:
    token = _require_token(account)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    games: List[Dict] = []

    try:
        with httpx.Client(timeout=20) as client:
            resp = client.get(
                "https://api.accounts.nintendo.com/2.0.0/users/me/games",
                headers=headers,
            )
            _handle_http_status(resp)
            data = resp.json()
            for item in data.get("items") or data.get("games") or []:
                gid = str(item.get("applicationId") or item.get("id") or "").strip()
                title = str(item.get("name") or item.get("title") or "").strip()
                if gid and title:
                    games.append({
                        "platform": "nintendo",
                        "platform_game_id": gid,
                        "title": title,
                        "playtime_minutes": int(item.get("totalPlayTimeMinutes") or 0),
                    })
    except httpx.RequestError as exc:
        raise PlatformUnavailableError("Nintendo service unreachable.") from exc

    return games


_FETCHERS = {
    "steam": fetch_steam_library,
    "gog": fetch_gog_library,
    "epic": fetch_epic_library,
    "xbox": fetch_xbox_library,
    "itch": fetch_itch_library,
    "battlenet": fetch_battlenet_library,
    "ea": fetch_ea_library,
    "ubisoft": fetch_ubisoft_library,
    "playstation": fetch_playstation_library,
    "nintendo": fetch_nintendo_library,
}


def fetch_platform_library(platform: str, account: Dict) -> List[Dict]:
    """Fetch owned games for a single verified connected platform account."""
    fetcher = _FETCHERS.get(platform)
    if fetcher is None:
        raise PlatformUnavailableError(f"Library sync is not supported for {platform}.")
    # Platforms without OAuth tokens (connected via profile handle) skip private OAuth endpoints cleanly.
    if platform not in ("steam", "gog") and not account.get("access_token"):
        return []
    return fetcher(account)
