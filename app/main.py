import asyncio
import hmac
import inspect
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit
from fastapi import Depends, FastAPI, HTTPException, Path as FastAPIPath, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
import requests
from starlette.concurrency import run_in_threadpool

from .auth import install_auth, optional_user, require_user
from .frontend import FrontendFiles
from .game_accounts import router as game_accounts_router, sync_account
from . import db, library_sync, notifications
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
from .money import (
    derive_store_id,
    extract_external_id,
    minor_to_major,
    normalize_currency,
    normalize_region,
    to_minor_units,
)
from .sources.catalog import fetch_catalog_deals, fetch_stores

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    stop_event = asyncio.Event()
    sync_worker = asyncio.create_task(library_sync.periodic_sync_worker(stop_event))
    alerts_worker = asyncio.create_task(notifications.periodic_alerts_worker(stop_event))
    logger.info("Application started and database ready")
    try:
        yield
    finally:
        stop_event.set()
        sync_worker.cancel()
        alerts_worker.cancel()
        with suppress(asyncio.CancelledError):
            await sync_worker
        with suppress(asyncio.CancelledError):
            await alerts_worker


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
    region: Optional[str] = Field(default=None, max_length=16)
    currency: Optional[str] = Field(default=None, max_length=16)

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
    store_id: Optional[str] = Field(default=None, max_length=64)
    platform_game_id: Optional[str] = Field(default=None, max_length=128)
    region: str = Field(default="US", max_length=16)
    currency: Optional[str] = Field(default=None, max_length=16)
    sale_price: Optional[float] = Field(default=None, ge=0, le=999_999_999_999.99)
    normal_price: Optional[float] = Field(default=None, ge=0, le=999_999_999_999.99)
    savings: Optional[float] = Field(default=None, ge=0, le=100)
    target_price: Optional[float] = Field(default=None, ge=0, le=999_999_999_999.99)
    sale_price_minor: Optional[int] = Field(default=None, ge=0, le=99_999_999_999_999)
    normal_price_minor: Optional[int] = Field(default=None, ge=0, le=99_999_999_999_999)
    target_price_minor: Optional[int] = Field(default=None, ge=0, le=99_999_999_999_999)

    @model_validator(mode="after")
    def validate_sale_price_present(self):
        if self.sale_price_minor is None and self.sale_price is None:
            raise ValueError("sale_price or sale_price_minor is required; missing price cannot be saved.")
        return self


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


def _call_fetch_catalog_deals(**kwargs):
    sig = inspect.signature(fetch_catalog_deals)
    has_var_kw = any(
        param.kind == inspect.Parameter.VAR_KEYWORD
        for param in sig.parameters.values()
    )
    if has_var_kw:
        return fetch_catalog_deals(**kwargs)
    accepted = {k: v for k, v in kwargs.items() if k in sig.parameters}
    return fetch_catalog_deals(**accepted)


def _normalize_deal_item(raw_deal: dict, default_region: str, default_currency: str) -> dict:
    deal = dict(raw_deal or {})
    eff_store_id = derive_store_id(deal.get("store_id"), deal.get("store_name"))
    deal["store_id"] = deal.get("store_id") or eff_store_id

    raw_region = deal.get("region")
    try:
        deal_region = normalize_region(raw_region or default_region)
    except ValueError:
        deal_region = default_region

    raw_currency = deal.get("currency")
    try:
        if raw_currency:
            deal_currency = normalize_currency(raw_currency, deal_region)
        elif raw_region:
            deal_currency = normalize_currency(None, deal_region)
        else:
            deal_currency = default_currency
    except ValueError:
        deal_currency = default_currency

    raw_sale_minor = deal.get("sale_price_minor")
    if raw_sale_minor is not None and not isinstance(raw_sale_minor, bool):
        sale_minor: Optional[int] = int(raw_sale_minor)
    elif deal.get("sale_price") is not None:
        try:
            sale_minor = to_minor_units(deal.get("sale_price"))
        except ValueError:
            sale_minor = None
    else:
        sale_minor = None

    raw_normal_minor = deal.get("normal_price_minor")
    if raw_normal_minor is not None and not isinstance(raw_normal_minor, bool):
        normal_minor: Optional[int] = int(raw_normal_minor)
    elif deal.get("normal_price") is not None:
        try:
            normal_minor = to_minor_units(deal.get("normal_price"))
        except ValueError:
            normal_minor = None
    else:
        normal_minor = None

    if normal_minor is None and sale_minor is not None:
        normal_minor = sale_minor

    deal["region"] = deal_region
    deal["currency"] = deal_currency
    deal["sale_price_minor"] = sale_minor
    deal["normal_price_minor"] = normal_minor
    if deal.get("sale_price") is None and sale_minor is not None:
        deal["sale_price"] = minor_to_major(sale_minor)
    if deal.get("normal_price") is None and normal_minor is not None:
        deal["normal_price"] = minor_to_major(normal_minor)
    return deal


def _enrich_deals_with_history(deals: list[dict], norm_region: str, norm_currency: str) -> list[dict]:
    if not deals:
        return []

    product_ids: dict = {}
    enrichments: dict = {}

    if os.getenv("DATABASE_URL"):
        try:
            obs = db.record_catalog_observations(
                deals,
                default_region=norm_region,
                default_currency=norm_currency,
            )
            if isinstance(obs, dict):
                product_ids = obs.get("product_ids") or {}
                enrichments = obs.get("enrichments") or {}
        except Exception as exc:
            logger.warning("Price history observation skipped (%s)", type(exc).__name__)

    enriched = []
    for deal in deals:
        item = dict(deal)
        eff_store_id = derive_store_id(item.get("store_id"), item.get("store_name"))
        ext_id = extract_external_id(
            eff_store_id,
            item.get("platform_game_id"),
            item.get("steam_app_id"),
            item.get("deal_url"),
        )
        deal_region = item.get("region") or norm_region
        deal_currency = item.get("currency") or norm_currency
        pid = product_ids.get((eff_store_id, ext_id))
        enr = enrichments.get((eff_store_id, ext_id, deal_region, deal_currency), {})

        item["product_id"] = enr.get("product_id") or pid or item.get("product_id")
        item["historical_low_minor"] = enr.get("historical_low_minor")
        item["historical_low"] = enr.get("historical_low")
        item["is_historical_low"] = bool(enr.get("is_historical_low", False))
        item["false_discount"] = bool(enr.get("false_discount", False))
        item["false_discount_details"] = enr.get("false_discount_details")
        enriched.append(item)
    return enriched


def mark_deals(
    deals,
    user_id: Optional[int],
    hide_owned: bool = False,
    region: Optional[str] = None,
    currency: Optional[str] = None,
):
    """Mark deals with ownership and favorite flags across all synced platforms."""
    if user_id is None:
        return [dict(deal, owned=False, is_favorite=False) for deal in deals]
    keys = owned_game_keys(user_id)
    fav_urls = favorite_deal_urls(user_id, region=region, currency=currency)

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
    region: str = Query(default="US"),
    currency: Optional[str] = Query(default=None),
    page: int = Query(default=0, ge=0),
    page_size: int = Query(default=60, ge=1, le=100),
    user=Depends(optional_user),
):
    if min_discount > max_discount:
        raise HTTPException(status_code=400, detail="min_discount cannot be greater than max_discount.")

    try:
        norm_region = normalize_region(region)
        norm_currency = normalize_currency(currency, norm_region)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None

    user_id = user["id"] if user else None

    try:
        effective_store = store_id or ("steam" if source == "steam" else None)
        if effective_store == "steam_direct":
            effective_store = "steam"

        loaded = _call_fetch_catalog_deals(
            min_discount=min_discount,
            max_discount=max_discount,
            store_id=effective_store,
            title=title,
            max_price=max_price,
            free_only=free_only,
            page=page,
            page_size=page_size,
            region=norm_region,
            currency=norm_currency,
        )

        normalized = [
            _normalize_deal_item(raw, norm_region, norm_currency)
            for raw in (loaded.get("deals") or [])
        ]
        enriched = _enrich_deals_with_history(normalized, norm_region, norm_currency)
        marked = mark_deals(
            enriched,
            user_id,
            hide_owned=hide_owned,
            region=norm_region,
            currency=norm_currency,
        )

        return {
            "deals": marked,
            "next_page": loaded.get("next_page"),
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
    try:
        norm_region = normalize_region(payload.region)
        norm_currency = normalize_currency(payload.currency, norm_region)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None

    try:
        eff_sale_minor = (
            payload.sale_price_minor
            if payload.sale_price_minor is not None
            else to_minor_units(payload.sale_price)
        )
        eff_normal_minor = (
            payload.normal_price_minor
            if payload.normal_price_minor is not None
            else to_minor_units(payload.normal_price)
        )
        eff_target_minor = (
            payload.target_price_minor
            if payload.target_price_minor is not None
            else to_minor_units(payload.target_price)
        )
    except ValueError as err:
        raise HTTPException(status_code=422, detail=str(err)) from None

    if eff_sale_minor is None:
        raise HTTPException(status_code=422, detail="sale_price or sale_price_minor is required.")
    if eff_normal_minor is None:
        eff_normal_minor = eff_sale_minor

    if payload.savings is not None:
        eff_savings = float(payload.savings)
    elif eff_normal_minor > 0 and eff_normal_minor > eff_sale_minor:
        eff_savings = round((eff_normal_minor - eff_sale_minor) * 100.0 / eff_normal_minor, 2)
    else:
        eff_savings = 0.0

    saved = add_favorite(
        user_id=user["id"],
        title=payload.title.strip(),
        store_name=payload.store_name.strip(),
        deal_url=payload.deal_url.strip(),
        sale_price=payload.sale_price,
        normal_price=payload.normal_price,
        savings=eff_savings,
        target_price=payload.target_price,
        region=norm_region,
        currency=norm_currency,
        store_id=payload.store_id,
        platform_game_id=payload.platform_game_id,
        sale_price_minor=eff_sale_minor,
        normal_price_minor=eff_normal_minor,
        target_price_minor=eff_target_minor,
    )

    if isinstance(saved, dict):
        result = dict(saved)
        result.setdefault("sale_price", minor_to_major(result.get("sale_price_minor")))
        result.setdefault("normal_price", minor_to_major(result.get("normal_price_minor")))
        result.setdefault("target_price", minor_to_major(result.get("target_price_minor")))
        result["status"] = "saved"
        return result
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
    try:
        norm_region = normalize_region(payload.region) if payload.region is not None else None
        norm_currency = (
            normalize_currency(payload.currency, norm_region)
            if payload.currency is not None
            else None
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None

    deleted = delete_favorite_by_url(
        payload.deal_url.strip(),
        user["id"],
        region=norm_region,
        currency=norm_currency,
    )
    return {"status": "deleted" if deleted else "not_found"}


def _infer_store_id_from_url(deal_url: Optional[str]) -> Optional[str]:
    host = urlsplit(str(deal_url or "").strip()).netloc.lower()
    if not host:
        return None
    if "steampowered.com" in host:
        return "steam"
    if "gog.com" in host:
        return "gog"
    if "epicgames.com" in host:
        return "epic"
    if "xbox.com" in host or "microsoft.com" in host:
        return "xbox"
    if "playstation.com" in host:
        return "playstation"
    if "nintendo.com" in host:
        return "nintendo"
    if "ea.com" in host:
        return "ea"
    if "ubisoft.com" in host:
        return "ubisoft"
    if "battle.net" in host:
        return "battlenet"
    if "itch.io" in host:
        return "itch"
    return None


@app.get("/api/products/{product_id}/price-history")
def product_price_history(
    product_id: int = FastAPIPath(..., ge=1),
    region: str = Query(default="US"),
    currency: Optional[str] = Query(default=None),
):
    try:
        norm_region = normalize_region(region)
        norm_currency = normalize_currency(currency, norm_region)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None

    return db.get_price_history(product_id, region=norm_region, currency=norm_currency)


@app.get("/api/price-history")
def lookup_price_history(
    store_id: Optional[str] = Query(default=None),
    external_id: Optional[str] = Query(default=None),
    deal_url: Optional[str] = Query(default=None),
    region: str = Query(default="US"),
    currency: Optional[str] = Query(default=None),
):
    try:
        norm_region = normalize_region(region)
        norm_currency = normalize_currency(currency, norm_region)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None

    if not (external_id and external_id.strip()) and not (deal_url and deal_url.strip()):
        raise HTTPException(status_code=400, detail="Provide external_id or deal_url.")

    inferred_store = store_id or _infer_store_id_from_url(deal_url)
    eff_store_id = derive_store_id(inferred_store, None)
    eff_external_id = extract_external_id(eff_store_id, external_id, None, deal_url)
    if not eff_external_id:
        raise HTTPException(status_code=400, detail="Could not resolve product identifier.")

    product = db.get_product_by_external(eff_store_id, eff_external_id)
    if product is None:
        return {
            "product_id": None,
            "region": norm_region,
            "currency": norm_currency,
            "points": [],
            "point_count": 0,
            "single_point": False,
            "historical_low_minor": None,
            "historical_low": None,
            "is_historical_low": False,
            "false_discount": False,
            "false_discount_details": None,
        }

    return db.get_price_history(product["id"], region=norm_region, currency=norm_currency)


def _with_telegram_top_level(status: dict) -> dict:
    if not isinstance(status, dict):
        return status
    out = dict(status)
    conn = out.get("connection")
    if isinstance(conn, dict):
        out.setdefault("username", conn.get("username"))
        out.setdefault("connected_at", conn.get("connected_at"))
    return out


@app.get("/api/notifications/telegram")
def telegram_status(user=Depends(require_user)):
    return _with_telegram_top_level(notifications.get_telegram_status(user["id"]))


@app.post("/api/notifications/telegram/link")
def telegram_create_link(user=Depends(require_user)):
    return notifications.create_telegram_link(user["id"])


@app.post("/api/notifications/telegram/check-link")
def telegram_check_link(user=Depends(require_user)):
    return _with_telegram_top_level(notifications.check_telegram_link_via_updates(user["id"]))


@app.delete("/api/notifications/telegram")
def telegram_unlink(user=Depends(require_user)):
    deleted = db.delete_telegram_connection(user["id"])
    return {"status": "deleted" if deleted else "not_found"}


@app.post("/api/telegram/webhook")
async def telegram_webhook(request: Request):
    expected_secret = (os.getenv("TELEGRAM_WEBHOOK_SECRET") or "").strip()
    if expected_secret:
        provided_secret = request.headers.get("x-telegram-bot-api-secret-token") or ""
        if not hmac.compare_digest(provided_secret, expected_secret):
            raise HTTPException(status_code=403, detail="Invalid webhook secret.")

    try:
        update = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload.") from None

    if not isinstance(update, dict):
        raise HTTPException(status_code=400, detail="Webhook payload must be a JSON object.")

    return await run_in_threadpool(notifications.handle_telegram_webhook_update, update)


@app.post("/api/alerts/check")
def alerts_check(request: Request):
    provided_cron = request.headers.get("x-cron-secret")
    if provided_cron is not None:
        expected_cron = (os.getenv("ALERTS_CRON_SECRET") or "").strip()
        if not expected_cron or not hmac.compare_digest(provided_cron, expected_cron):
            raise HTTPException(status_code=403, detail="Invalid cron secret.")
        return notifications.check_and_send_price_alerts(user_id=None)

    user = optional_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in or provide a valid cron secret.")
    return notifications.check_and_send_price_alerts(user_id=user["id"])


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
