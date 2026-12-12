"""Telegram bot linking, price-alert verification, and delivery deduplication."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from typing import Callable, Optional, Protocol

import httpx

from . import db
from .money import (
    derive_store_id,
    extract_external_id,
    normalize_currency,
    normalize_region,
    to_minor_units,
)

logger = logging.getLogger(__name__)

_START_COMMAND_RE = re.compile(
    r"^/start(?:@[A-Za-z0-9_]+)?\s+([A-Za-z0-9_\-=]+)(?:\s+.*)?$"
)


class TelegramError(RuntimeError):
    """Base error raised for Telegram Bot API failures."""


class TelegramConfigurationError(TelegramError):
    """Raised when Telegram bot configuration is missing."""


class TelegramWebhookConflictError(TelegramError):
    """Raised when getUpdates returns HTTP 409 because a webhook is active."""


class TelegramClient(Protocol):
    def send_message(self, chat_id: str, text: str) -> dict: ...

    def get_updates(
        self, offset: Optional[int] = None, timeout: int = 0
    ) -> list[dict]: ...


class BotApiTelegramClient:
    """Synchronous Telegram Bot API client backed by httpx.Client."""

    def __init__(self, bot_token: str, timeout: float = 10.0) -> None:
        token = (bot_token or "").strip()
        if not token:
            raise TelegramConfigurationError("TELEGRAM_BOT_TOKEN is not configured")
        self.bot_token = token
        self.timeout = float(timeout)
        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"

    def send_message(self, chat_id: str, text: str) -> dict:
        url = f"{self.base_url}/sendMessage"
        payload = {"chat_id": str(chat_id), "text": text}
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(url, json=payload)
            if response.status_code >= 400:
                response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict) or not data.get("ok"):
            desc = data.get("description") if isinstance(data, dict) else "Invalid response"
            raise TelegramError(str(desc or "Telegram sendMessage failed"))
        result = data.get("result")
        return result if isinstance(result, dict) else {}

    def get_updates(
        self, offset: Optional[int] = None, timeout: int = 0
    ) -> list[dict]:
        url = f"{self.base_url}/getUpdates"
        params: dict[str, int] = {"timeout": max(0, int(timeout))}
        if offset is not None:
            params["offset"] = int(offset)

        with httpx.Client(timeout=self.timeout) as client:
            response = client.get(url, params=params)
            if response.status_code == 409:
                raise TelegramWebhookConflictError(
                    "Cannot use getUpdates while a Telegram webhook is active"
                )
            if response.status_code >= 400:
                response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise TelegramError("Invalid Telegram getUpdates response")
        if not data.get("ok"):
            if data.get("error_code") == 409:
                raise TelegramWebhookConflictError(
                    str(data.get("description") or "Webhook active")
                )
            raise TelegramError(str(data.get("description") or "Telegram getUpdates failed"))
        result = data.get("result")
        return list(result) if isinstance(result, list) else []


def get_bot_username() -> Optional[str]:
    raw = (os.getenv("TELEGRAM_BOT_USERNAME") or "").strip().lstrip("@")
    return raw or None


def get_telegram_client(
    telegram_client: Optional[TelegramClient] = None,
) -> Optional[TelegramClient]:
    if telegram_client is not None:
        return telegram_client
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        return None
    return BotApiTelegramClient(token)


def get_telegram_status(user_id: int) -> dict:
    conn = db.get_telegram_connection(user_id)
    return {
        "connected": bool(conn and conn.get("enabled")),
        "bot_username": get_bot_username(),
        "bot_configured": bool((os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()),
        "connection": conn,
    }


def create_telegram_link(user_id: int, ttl_minutes: int = 15) -> dict:
    """Generate a single-use Telegram /start deep-link token for user_id."""
    token = db.create_telegram_link_token(user_id, ttl_minutes=ttl_minutes)
    bot_username = get_bot_username()
    deep_link = f"https://t.me/{bot_username}?start={token}" if bot_username else None
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=int(ttl_minutes))
    ).isoformat()
    return {
        "token": token,
        "bot_username": bot_username,
        "deep_link": deep_link,
        "expires_at": expires_at,
    }


def _extract_start_command(update: dict) -> Optional[dict]:
    if not isinstance(update, dict):
        return None
    message = update.get("message") or update.get("edited_message")
    if not isinstance(message, dict):
        return None
    text = (message.get("text") or "").strip()
    match = _START_COMMAND_RE.match(text)
    if not match:
        return None

    chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
    sender = message.get("from") if isinstance(message.get("from"), dict) else {}
    raw_chat_id = chat.get("id") if chat.get("id") is not None else sender.get("id")
    if raw_chat_id is None:
        return None

    username = sender.get("username") or chat.get("username")
    return {
        "token": match.group(1).strip(),
        "chat_id": str(raw_chat_id),
        "username": str(username) if username else None,
    }


def _send_link_confirmation(
    client: Optional[TelegramClient], chat_id: str
) -> None:
    if client is None:
        return
    try:
        client.send_message(
            chat_id,
            "Telegram notifications connected! You will receive price alerts when your favorites drop below your target price.",
        )
    except Exception as exc:
        logger.warning(
            "Failed to send Telegram link confirmation (%s)", type(exc).__name__
        )


def handle_telegram_webhook_update(
    update: dict,
    telegram_client: Optional[TelegramClient] = None,
) -> dict:
    """Handle an incoming Telegram webhook update and link the matching user."""
    parsed = _extract_start_command(update)
    if not parsed:
        return {"ok": True, "linked": False, "reason": "ignored"}

    user_id = db.consume_telegram_link_token(parsed["token"])
    if user_id is None:
        return {"ok": True, "linked": False, "reason": "invalid_or_expired_token"}

    conn = db.upsert_telegram_connection(
        user_id=user_id,
        chat_id=parsed["chat_id"],
        username=parsed["username"],
        enabled=True,
    )
    client = get_telegram_client(telegram_client)
    _send_link_confirmation(client, parsed["chat_id"])
    return {
        "ok": True,
        "linked": True,
        "user_id": user_id,
        "chat_id": parsed["chat_id"],
        "username": parsed["username"],
        "connection": conn,
    }


def check_telegram_link_via_updates(
    user_id: int,
    telegram_client: Optional[TelegramClient] = None,
) -> dict:
    """
    Poll Telegram getUpdates for a /start <token> belonging ONLY to user_id.

    Handles HTTP 409 (webhook active) gracefully without crashing.
    """
    client = get_telegram_client(telegram_client)
    if client is None:
        existing = db.get_telegram_connection(user_id)
        if existing and existing.get("enabled"):
            return {"connected": True, "connection": existing}
        return {"connected": False, "detail": "bot_not_configured"}

    try:
        updates = client.get_updates(timeout=0)
    except TelegramWebhookConflictError:
        existing = db.get_telegram_connection(user_id)
        if existing and existing.get("enabled"):
            return {"connected": True, "connection": existing}
        return {"connected": False, "detail": "webhook_active"}
    except httpx.HTTPStatusError as exc:
        if exc.response is not None and exc.response.status_code == 409:
            existing = db.get_telegram_connection(user_id)
            if existing and existing.get("enabled"):
                return {"connected": True, "connection": existing}
            return {"connected": False, "detail": "webhook_active"}
        logger.warning("Telegram getUpdates failed (%s)", type(exc).__name__)
        return {"connected": False, "detail": "telegram_unavailable"}
    except Exception as exc:
        logger.warning("Telegram getUpdates failed (%s)", type(exc).__name__)
        return {"connected": False, "detail": "telegram_unavailable"}

    for update in reversed(updates):
        parsed = _extract_start_command(update)
        if not parsed:
            continue
        matched_user_id = db.consume_telegram_link_token(
            parsed["token"], user_id=user_id
        )
        if matched_user_id == user_id:
            conn = db.upsert_telegram_connection(
                user_id=user_id,
                chat_id=parsed["chat_id"],
                username=parsed["username"],
                enabled=True,
            )
            _send_link_confirmation(client, parsed["chat_id"])
            return {"connected": True, "connection": conn}

    existing = db.get_telegram_connection(user_id)
    if existing and existing.get("enabled"):
        return {"connected": True, "connection": existing}
    return {"connected": False, "detail": "pending"}


def format_minor_price(amount_minor: int, currency: str) -> str:
    """Format minor units into a readable currency string without mixing currencies."""
    curr = normalize_currency(currency)
    major = int(amount_minor) / 100.0
    if curr == "USD":
        return f"${major:,.2f}"
    if int(amount_minor) % 100 == 0:
        formatted = f"{int(amount_minor) // 100:,}".replace(",", " ")
    else:
        formatted = f"{major:,.2f}".replace(",", " ")
    return f"{formatted} ₸"


def format_price_alert_message(
    candidate: dict,
    fresh_price_minor: int,
) -> str:
    currency = normalize_currency(candidate.get("currency"), candidate.get("region"))
    region = normalize_region(candidate.get("region"))
    title = candidate.get("title") or "Game"
    store_name = candidate.get("store_name") or candidate.get("store_id") or ""
    deal_url = candidate.get("deal_url") or ""
    target_minor = int(candidate["target_price_minor"])

    current_str = format_minor_price(int(fresh_price_minor), currency)
    target_str = format_minor_price(target_minor, currency)

    lines = [
        f"Price drop alert: {title}",
        f"Current price: {current_str} ({region} / {currency})",
        f"Your target: {target_str}",
    ]
    if store_name:
        lines.append(f"Store: {store_name}")
    if deal_url:
        lines.append(deal_url)
    return "\n".join(lines)


def _norm_url(url: Optional[str]) -> str:
    return (url or "").split("?", 1)[0].rstrip("/").lower()


def fetch_live_price_for_candidate(candidate: dict) -> Optional[dict]:
    """
    Fetch the latest live price for a favorite candidate and record it to price_history.

    Uses lazy imports for app.sources.steam and app.sources.catalog.
    """
    from app.sources import catalog as catalog_source, steam as steam_source

    region = normalize_region(candidate.get("region"))
    currency = normalize_currency(candidate.get("currency"), region)
    store_id = derive_store_id(candidate.get("store_id"), candidate.get("store_name"))
    deal_url = (candidate.get("deal_url") or "").strip()
    ext_id = extract_external_id(
        store_id,
        candidate.get("platform_game_id") or candidate.get("external_id"),
        None,
        deal_url,
    )

    fresh: Optional[dict] = None

    if (store_id == "steam" or "store.steampowered.com" in deal_url.lower()) and ext_id.isdigit():
        fresh = steam_source.fetch_steam_app_price(ext_id, region=region)
    else:
        try:
            catalog_res = catalog_source.fetch_catalog_deals(
                min_discount=0,
                max_discount=100,
                store_id=store_id if store_id != "unknown" else None,
                title=candidate.get("title"),
                region=region,
                currency=currency,
                page=0,
                page_size=60,
            )
        except Exception as exc:
            logger.warning(
                "Catalog live price fetch failed for %s (%s)",
                candidate.get("title"),
                type(exc).__name__,
            )
            return None

        target_url = _norm_url(deal_url)
        deals = catalog_res.get("deals") if isinstance(catalog_res, dict) else []
        matched = None
        for deal in deals or []:
            if not isinstance(deal, dict):
                continue
            deal_curr = (deal.get("currency") or "").upper()
            if deal_curr and deal_curr != currency:
                continue
            if target_url and _norm_url(deal.get("deal_url")) == target_url:
                matched = deal
                break
            deal_store = derive_store_id(deal.get("store_id"), deal.get("store_name"))
            deal_ext = extract_external_id(
                deal_store,
                deal.get("platform_game_id"),
                deal.get("steam_app_id"),
                deal.get("deal_url"),
            )
            if deal_store == store_id and ext_id and deal_ext == ext_id:
                matched = deal
                break

        if matched is not None:
            sale_minor = matched.get("sale_price_minor")
            if sale_minor is None and matched.get("sale_price") is not None:
                sale_minor = to_minor_units(matched.get("sale_price"))
            reg_minor = matched.get("normal_price_minor")
            if reg_minor is None and matched.get("normal_price") is not None:
                reg_minor = to_minor_units(matched.get("normal_price"))
            if reg_minor is None and sale_minor is not None:
                reg_minor = sale_minor
            fresh = {
                "sale_price_minor": sale_minor,
                "regular_price_minor": reg_minor,
                "discount_percent": float(matched.get("savings") or 0.0),
                "currency": (matched.get("currency") or currency).upper(),
            }

    if fresh is None:
        return None

    fresh = dict(fresh)
    fresh_currency = (fresh.get("currency") or "").upper()
    if (
        fresh.get("sale_price_minor") is not None
        and candidate.get("product_id") is not None
        and fresh_currency == currency
    ):
        try:
            obs = db.record_price_observation(
                product_id=int(candidate["product_id"]),
                region=region,
                currency=currency,
                final_price_minor=int(fresh["sale_price_minor"]),
                regular_price_minor=(
                    int(fresh["regular_price_minor"])
                    if fresh.get("regular_price_minor") is not None
                    else int(fresh["sale_price_minor"])
                ),
                discount_percent=float(fresh.get("discount_percent") or 0.0),
            )
            if obs.get("interval_id") is not None:
                fresh["interval_id"] = obs["interval_id"]
        except Exception as exc:
            logger.warning(
                "Failed to record fresh price observation for product %s (%s)",
                candidate.get("product_id"),
                type(exc).__name__,
            )

    return fresh


def check_and_send_price_alerts(
    user_id: Optional[int] = None,
    telegram_client: Optional[TelegramClient] = None,
    price_fetcher: Optional[Callable[[dict], Optional[dict]]] = None,
) -> dict:
    """
    Evaluate favorites below target_price, verify fresh prices, deduplicate via
    notification_log, and send Telegram alerts.
    """
    summary = {
        "checked": 0,
        "sent": 0,
        "cancelled_stale": 0,
        "deduplicated": 0,
        "failed": 0,
        "skipped": 0,
    }

    client = get_telegram_client(telegram_client)
    if client is None:
        return summary

    candidates = db.list_telegram_alert_candidates(user_id=user_id)
    fetcher = price_fetcher or fetch_live_price_for_candidate

    for candidate in candidates:
        summary["checked"] += 1
        target_price_minor = candidate.get("target_price_minor")
        candidate_price_minor = candidate.get("candidate_price_minor")
        chat_id = candidate.get("chat_id")
        currency = candidate.get("currency")
        region = candidate.get("region") or "US"

        if (
            target_price_minor is None
            or candidate_price_minor is None
            or not chat_id
            or not currency
        ):
            summary["skipped"] += 1
            continue

        rule_key = f"target_price:{candidate['favorite_id']}"
        channel = "telegram"
        interval_id = candidate.get("interval_id")
        if interval_id is not None:
            event_key = f"interval:{interval_id}:target:{target_price_minor}"
        else:
            event_key = (
                f"price:{region}:{currency}:{candidate_price_minor}:target:{target_price_minor}"
            )

        log_id = db.claim_notification_log(
            user_id=candidate["user_id"],
            rule_key=rule_key,
            channel=channel,
            event_key=event_key,
            favorite_id=candidate["favorite_id"],
            price_minor=candidate_price_minor,
            target_price_minor=target_price_minor,
            currency=currency,
        )
        if log_id is None:
            summary["deduplicated"] += 1
            continue

        try:
            fresh = fetcher(candidate)
        except Exception as exc:
            logger.warning(
                "Fresh price check failed for favorite %s (%s)",
                candidate.get("favorite_id"),
                type(exc).__name__,
            )
            db.update_notification_log_status(
                log_id,
                "failed",
                error_detail=f"price_fetch_error:{type(exc).__name__}",
            )
            summary["failed"] += 1
            continue

        fresh_price = fresh.get("sale_price_minor") if isinstance(fresh, dict) else None
        fresh_currency = (
            str(fresh.get("currency") or "").upper() if isinstance(fresh, dict) else ""
        )

        if (
            not isinstance(fresh, dict)
            or fresh_price is None
            or fresh_currency != str(currency).upper()
            or int(fresh_price) >= int(target_price_minor)
        ):
            if not isinstance(fresh, dict) or fresh_price is None:
                reason = "missing_price"
            elif fresh_currency != str(currency).upper():
                reason = f"currency_mismatch:{fresh_currency}!={currency}"
            else:
                reason = f"stale_price:{fresh_price}>={target_price_minor}"

            db.update_notification_log_status(
                log_id,
                "cancelled_stale",
                price_minor=int(fresh_price) if isinstance(fresh_price, int) else None,
                error_detail=reason,
            )
            summary["cancelled_stale"] += 1
            continue

        text = format_price_alert_message(candidate, int(fresh_price))
        try:
            client.send_message(str(chat_id), text)
        except Exception as exc:
            logger.warning(
                "Telegram delivery failed for favorite %s (%s)",
                candidate.get("favorite_id"),
                type(exc).__name__,
            )
            db.update_notification_log_status(
                log_id,
                "failed",
                price_minor=int(fresh_price),
                error_detail=f"{type(exc).__name__}: {str(exc)[:240]}",
            )
            summary["failed"] += 1
            continue

        db.update_notification_log_status(
            log_id,
            "sent",
            price_minor=int(fresh_price),
        )
        new_interval_id = fresh.get("interval_id")
        if new_interval_id is not None and new_interval_id != interval_id:
            db.record_notification_sent_for_interval(
                user_id=candidate["user_id"],
                rule_key=rule_key,
                channel=channel,
                event_key=f"interval:{new_interval_id}:target:{target_price_minor}",
                favorite_id=candidate["favorite_id"],
                price_minor=int(fresh_price),
                target_price_minor=target_price_minor,
                currency=currency,
            )
        summary["sent"] += 1

    return summary


async def periodic_alerts_worker(stop_event: asyncio.Event) -> None:
    """Background loop for periodic target_price checks (Render Free tier compatible)."""
    try:
        interval = int(os.getenv("PRICE_ALERT_INTERVAL_SECONDS", "1800"))
    except ValueError:
        interval = 1800
    if interval <= 0:
        return

    poll_sleep = interval
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_sleep)
            break
        except asyncio.TimeoutError:
            pass
        if not (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip():
            continue
        try:
            await asyncio.to_thread(check_and_send_price_alerts)
        except Exception as exc:
            logger.warning(
                "Background price alert cycle skipped (%s)", type(exc).__name__
            )
