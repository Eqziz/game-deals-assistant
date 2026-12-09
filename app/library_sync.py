"""Automatic multi-platform library synchronization and background polling."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import logging
import os
import threading
from typing import Dict, List, Optional

from starlette.concurrency import run_in_threadpool

from . import db, game_oauth
from .sources.libraries import (
    PlatformAuthExpiredError,
    PlatformLibraryError,
    PlatformPrivacyError,
    PlatformUnavailableError,
    fetch_platform_library,
)

logger = logging.getLogger(__name__)

_registry_lock = threading.Lock()
_account_locks: dict[tuple[int, str], threading.Lock] = {}


class AccountNotLinkedError(Exception):
    """Requested platform is not connected and verified for this user."""


def _lock_for(user_id: int, platform: str) -> threading.Lock:
    key = (user_id, platform)
    with _registry_lock:
        lock = _account_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _account_locks[key] = lock
        return lock


def _needs_token_refresh(account: Dict) -> bool:
    if account["platform"] == "steam":
        return False
    if not account.get("access_token") and account.get("refresh_token"):
        return True
    expires_at = account.get("token_expires_at")
    if expires_at is not None and account.get("refresh_token"):
        now = datetime.now(timezone.utc)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        return expires_at <= now + timedelta(seconds=60)
    return False


def _try_refresh_account_token(account: Dict) -> bool:
    refresh_tok = account.get("refresh_token")
    if not refresh_tok or account["platform"] == "steam":
        return False
    try:
        refreshed = game_oauth.refresh_access_token(account["platform"], refresh_tok)
    except Exception as exc:
        logger.warning("Token refresh failed for %s (%s)", account["platform"], type(exc).__name__)
        return False

    db.update_account_tokens(
        account["id"],
        refreshed["access_token"],
        refreshed.get("refresh_token"),
        refreshed.get("expires_in"),
    )
    account["access_token"] = refreshed["access_token"]
    if refreshed.get("refresh_token"):
        account["refresh_token"] = refreshed["refresh_token"]
    return True


def sync_single_account(account: Dict) -> Dict:
    """Synchronize one verified gaming platform account with full game reconciliation."""
    platform = account["platform"]
    user_id = account["user_id"]
    lock = _lock_for(user_id, platform)

    with lock:
        refreshed_already = False
        if _needs_token_refresh(account):
            refreshed_already = _try_refresh_account_token(account)

        try:
            try:
                games = fetch_platform_library(platform, account)
            except PlatformAuthExpiredError:
                if not refreshed_already and _try_refresh_account_token(account):
                    games = fetch_platform_library(platform, account)
                else:
                    raise
        except PlatformLibraryError as error:
            logger.warning("Library sync failed for %s (%s)", platform, type(error).__name__)
            db.set_account_sync_error(account["id"], error.code)
            raise
        except Exception as error:
            logger.warning("Unexpected library sync failure for %s (%s)", platform, type(error).__name__)
            db.set_account_sync_error(account["id"], "unavailable")
            raise PlatformUnavailableError("Platform is temporarily unavailable.") from None

        stats = db.reconcile_platform_library(
            user_id=user_id,
            platform=platform,
            platform_user_id=account["platform_user_id"],
            games=games,
        )
        if stats is None:
            raise AccountNotLinkedError(f"{platform} account changed during sync.")

        return {
            "platform": platform,
            "games_count": stats["games_count"],
            "removed_count": stats["removed_count"],
        }


def sync_platform_for_user(user_id: int, platform: str) -> Dict:
    """Force-synchronize one specific connected platform for a user."""
    accounts = db.get_user_accounts_for_sync(user_id, platform=platform, stale_seconds=0)
    if not accounts:
        raise AccountNotLinkedError(f"Connect and verify your {platform} account first.")
    result = sync_single_account(accounts[0])
    return {
        "status": "synced",
        "platform": platform,
        "games_count": result["games_count"],
        "removed_count": result["removed_count"],
    }


def sync_user_libraries(user_id: int, stale_seconds: int = 0) -> Dict:
    """Synchronize all connected gaming platforms for a user (optionally only stale ones)."""
    accounts = db.get_user_accounts_for_sync(user_id, stale_seconds=stale_seconds)
    synced_platforms: List[str] = []
    failed_platforms: List[Dict[str, str]] = []
    removed_total = 0

    if len(accounts) == 1:
        acc = accounts[0]
        try:
            res = sync_single_account(acc)
            synced_platforms.append(acc["platform"])
            removed_total += res["removed_count"]
        except PlatformLibraryError as err:
            failed_platforms.append({"platform": acc["platform"], "error": err.code})
        except AccountNotLinkedError:
            pass
    elif len(accounts) > 1:
        with ThreadPoolExecutor(max_workers=min(4, len(accounts))) as pool:
            futures = {acc["platform"]: pool.submit(sync_single_account, acc) for acc in accounts}
            for platform, future in futures.items():
                try:
                    res = future.result()
                    synced_platforms.append(platform)
                    removed_total += res["removed_count"]
                except PlatformLibraryError as err:
                    failed_platforms.append({"platform": platform, "error": err.code})
                except AccountNotLinkedError:
                    pass

    all_games = db.list_owned_games(user_id)
    return {
        "status": "synced",
        "attempted_count": len(accounts),
        "synced_platforms": synced_platforms,
        "failed_platforms": failed_platforms,
        "games_count": len(all_games),
        "removed_count": removed_total,
    }


def _sync_stale_batch(interval_seconds: int) -> None:
    stale_accounts = db.get_stale_accounts_for_sync(stale_seconds=interval_seconds, limit=20)
    for acc in stale_accounts:
        try:
            sync_single_account(acc)
        except Exception:
            # Individual account errors are already recorded in sync_error.
            continue


async def periodic_sync_worker(stop_event: asyncio.Event) -> None:
    """Background loop that keeps connected gaming libraries mirrored with platform changes."""
    try:
        interval = int(os.getenv("LIBRARY_SYNC_INTERVAL_SECONDS", "300"))
    except ValueError:
        interval = 300
    if interval <= 0:
        return

    poll_sleep = max(15, min(60, interval // 2))
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_sleep)
            break
        except asyncio.TimeoutError:
            pass
        try:
            await run_in_threadpool(_sync_stale_batch, interval)
        except Exception as exc:
            logger.warning("Background library sync cycle skipped (%s)", type(exc).__name__)
