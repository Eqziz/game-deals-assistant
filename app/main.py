import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit
from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
import requests

from .auth import install_auth, optional_user, require_user
from .frontend import FrontendFiles
from .game_accounts import router as game_accounts_router, sync_account
from . import library_sync
from .db import (
    init_db,
    check_db,
    add_favorite,
    list_favorites,
    delete_favorite,
    delete_favorite_by_url,
    favorite_deal_urls,
    list_connected_accounts,
    delete_account,
    list_owned_games,
    owned_game_keys,
)
from .sources.catalog import fetch_catalog_deals, fetch_stores

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    stop_event = asyncio.Event()
    worker = asyncio.create_task(library_sync.periodic_sync_worker(stop_event))
    logger.info("Application started and database ready")
    try:
        yield
    finally:
        stop_event.set()
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker


app = FastAPI(
    title="Game Deals Assistant",
    description="Track discounts across Steam, GOG, and Epic Games Store, connect gaming profiles, and auto-sync your multi-platform library.",
    version="1.0.0",
    lifespan=lifespan,
)

install_auth(app)
app.include_router(game_accounts_router)
frontend = FrontendFiles(STATIC_DIR)
app.mount("/static", frontend, name="static")


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)


class DealLink(InputModel):
    deal_url: str = Field(min_length=1, max_length=4096)

    @field_validator("deal_url")
    @classmethod
    def check_link(cls, value):
        url = urlsplit(value)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or "\\" in value or any(ord(ch) < 32 for ch in value)):
            raise ValueError("A valid HTTP or HTTPS store link is required.")
        return value


class FavoriteCreate(DealLink):
    title: str = Field(min_length=1, max_length=512)
    store_name: str = Field(min_length=1, max_length=128)
    sale_price: float = Field(..., ge=0, le=999_999_999_999.99)
    normal_price: float = Field(..., ge=0, le=999_999_999_999.99)
    savings: float = Field(..., ge=0, le=100)
    target_price: Optional[float] = Field(default=None, ge=0, le=999_999_999_999.99)


class LibrarySyncRequest(InputModel):
    model_config = ConfigDict(extra="forbid")
    if_stale_seconds: int = Field(default=0, ge=0, le=86400)


class SteamSyncRequest(InputModel):
    model_config = ConfigDict(extra="forbid")


@app.get("/")
def index():
    return frontend.page("index.html")


@app.get("/api/ready")
@app.get("/api/health")
def health():
    try:
        check_db()
    except Exception as error:
        logger.error("Database readiness failed (%s)", type(error).__name__)
        raise HTTPException(503, "Database unavailable.") from None
    return {
        "status": "ok",
        "app": "Game Deals Assistant",
        "version": "1.0.0",
    }


@app.get("/api/me")
def me(user=Depends(optional_user)):
    profile = {"name": user["name"], "email": user["email"]} if user else None
    return {"authenticated": bool(user), "user": profile}


@app.get("/api/stores")
def stores():
    all_stores = fetch_stores()
    return {
        "featured": all_stores,
        "all": all_stores,
    }


def mark_deals(deals, user_id: Optional[int], hide_owned: bool = False):
    """Mark deals with ownership and favorite flags across all synced platforms."""
    if user_id is None:
        return [dict(deal, owned=False, is_favorite=False) for deal in deals]
    keys = owned_game_keys(user_id)
    fav_urls = favorite_deal_urls(user_id)

    owned_titles = {
        game["title"].strip().lower()
        for game in list_owned_games(user_id)
        if game.get("title")
    }

    marked = []

    for deal in deals:
        store_name = (deal.get("store_name") or "").lower()
        source = deal.get("source") or ""
        platform_game_id = str(
            deal.get("platform_game_id")
            or deal.get("steam_app_id")
            or ""
        ).lower()

        title = (deal.get("title") or "").strip().lower()
        if "steam" in store_name or source == "steam":
            platform = "steam"
        elif "gog" in store_name or source == "gog":
            platform = "gog"
        elif "epic" in store_name or source == "epic":
            platform = "epic"
        elif "xbox" in store_name or source == "xbox":
            platform = "xbox"
        elif "playstation" in store_name or source == "playstation":
            platform = "playstation"
        elif "nintendo" in store_name or source == "nintendo":
            platform = "nintendo"
        elif "ubisoft" in store_name or source == "ubisoft":
            platform = "ubisoft"
        elif "battle.net" in store_name or source == "battlenet":
            platform = "battlenet"
        elif "itch" in store_name or source == "itch":
            platform = "itch"
        elif store_name == "ea" or source == "ea":
            platform = "ea"
        else:
            platform = "unknown"

        is_owned = False
        if platform_game_id and (platform, platform_game_id) in keys:
            is_owned = True
        elif str(deal.get("steam_app_id") or "").lower() and ("steam", str(deal.get("steam_app_id")).lower()) in keys:
            is_owned = True
        elif title and title in owned_titles:
            is_owned = True

        if hide_owned and is_owned:
            continue

        marked.append(dict(deal, owned=is_owned, is_favorite=deal.get("deal_url") in fav_urls))

    return marked


@app.get("/api/deals")
def deals(
    min_discount: int = Query(default=10, ge=0, le=100),
    max_discount: int = Query(default=100, ge=0, le=100),
    store_id: Optional[str] = None,
    title: Optional[str] = None,
    max_price: Optional[float] = Query(default=None, ge=0),
    free_only: bool = False,
    source: Optional[str] = None,
    hide_owned: bool = False,
    page: int = Query(default=0, ge=0),
    page_size: int = Query(default=60, ge=1, le=100),
    user=Depends(optional_user),
):
    if min_discount > max_discount:
        raise HTTPException(status_code=400, detail="min_discount cannot be greater than max_discount.")

    user_id = user["id"] if user else None

    try:
        effective_store = store_id or ("steam" if source == "steam" else None)
        if effective_store == "steam_direct":
            effective_store = "steam"

        loaded = fetch_catalog_deals(
            min_discount=min_discount,
            max_discount=max_discount,
            store_id=effective_store,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=page_size,
        )

        marked = mark_deals(loaded["deals"], user_id, hide_owned=hide_owned)

        return {
            "deals": marked,
            "next_page": loaded["next_page"],
            "unavailable_stores": loaded.get("unavailable_stores", []),
        }

    except requests.RequestException as error:
        logger.warning("Catalog provider failed (%s)", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Catalog provider temporarily unavailable.",
        ) from None


@app.post("/api/favorites")
def favorite_create(payload: FavoriteCreate, user=Depends(require_user)):
    add_favorite(
        user_id=user["id"],
        title=payload.title.strip(),
        store_name=payload.store_name.strip(),
        deal_url=payload.deal_url.strip(),
        sale_price=payload.sale_price,
        normal_price=payload.normal_price,
        savings=payload.savings,
        target_price=payload.target_price,
    )

    return {"status": "saved"}


@app.get("/api/favorites")
def favorite_list(user=Depends(require_user)):
    return list_favorites(user["id"])


@app.delete("/api/favorites/{favorite_id}")
def favorite_delete(favorite_id: int, user=Depends(require_user)):
    deleted = delete_favorite(favorite_id, user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Favorite not found")
    return {"status": "deleted"}


@app.post("/api/favorites/delete-by-url")
def favorite_delete_by_url(payload: DealLink, user=Depends(require_user)):
    deleted = delete_favorite_by_url(payload.deal_url.strip(), user["id"])
    return {"status": "deleted" if deleted else "not_found"}


@app.get("/api/accounts")
def accounts(user=Depends(require_user)):
    return list_connected_accounts(user["id"])


@app.delete("/api/accounts/{account_id}")
def unlink_profile(account_id: int, user=Depends(require_user)):
    if not delete_account(user["id"], account_id):
        raise HTTPException(404, "Profile not found")
    return {"status": "deleted"}


@app.get("/api/owned-games")
def owned_games(user=Depends(require_user)):
    return list_owned_games(user["id"])


@app.post("/api/library/sync")
def sync_all_libraries(payload: Optional[LibrarySyncRequest] = None, user=Depends(require_user)):
    stale_seconds = payload.if_stale_seconds if payload else 0
    result = library_sync.sync_user_libraries(user["id"], stale_seconds=stale_seconds)
    if (
        stale_seconds == 0
        and result["attempted_count"] > 0
        and not result["synced_platforms"]
        and all(f["error"] == "unavailable" for f in result["failed_platforms"])
    ):
        raise HTTPException(503, "Connected gaming platforms are temporarily unavailable.")
    return result


@app.post("/api/steam/sync")
def sync_steam_library(payload: Optional[SteamSyncRequest] = None, user=Depends(require_user)):
    return sync_account("steam", user=user)
