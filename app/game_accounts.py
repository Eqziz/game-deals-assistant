"""Link gaming identities to the current signed-in user and trigger automatic library sync."""

from datetime import datetime, timezone
import logging
import re
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
import httpx
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import auth, db, game_oauth, library_sync
from .sources.libraries import (
    PlatformAuthExpiredError,
    PlatformPrivacyError,
    PlatformUnavailableError,
    SYNCABLE_PLATFORMS,
)

router = APIRouter()
logger = logging.getLogger(__name__)
STEAM_ENDPOINT = "https://steamcommunity.com/openid/login"
OPENID = "http://specs.openid.net/auth/2.0"
SIGNED_FIELDS = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce", "assoc_handle"}


def _availability():
    return {"steam": True, **game_oauth.providers()}


class ProfileConnectRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    identifier: str = Field(min_length=1, max_length=256)


def _normalize_profile_identifier(platform: str, raw: str) -> tuple[str, str]:
    value = raw.strip()
    if value.startswith(("http://", "https://")):
        parsed = urlsplit(value)
        parts = [p for p in parsed.path.split("/") if p]
        if parts:
            value = parts[-1]
    value = value.strip().lstrip("@")
    if not value:
        raise HTTPException(400, "Enter a valid profile name or ID.")
    return value.lower() if platform in ("gog", "itch") else value, value


@router.get("/api/accounts/providers")
def providers(user=Depends(auth.require_user)):
    origin_ok = auth.valid_public_origin()
    return [
        {
            "platform": platform,
            "available": bool(origin_ok),
            "mode": "openid" if platform == "steam" else ("oauth" if available else "profile"),
            "library_sync_available": bool(
                platform in SYNCABLE_PLATFORMS and (platform in ("steam", "gog") or available)
            ),
        }
        for platform, available in _availability().items()
    ]


@router.post("/api/accounts/{platform}/profile")
async def connect_profile_handle(
    platform: str,
    payload: ProfileConnectRequest,
    request: Request,
    user=Depends(auth.require_user),
):
    available = _availability()
    if platform not in available:
        raise HTTPException(404, "Unknown platform.")
    if platform == "steam":
        raise HTTPException(400, "Use Steam OpenID connect for Steam.")
    session = request.cookies[auth.SESSION_COOKIE]
    subject, display_name = _normalize_profile_identifier(platform, payload.identifier)
    saved = await run_in_threadpool(
        db.save_verified_account,
        session,
        platform,
        subject,
        display_name,
    )
    if not saved:
        raise HTTPException(401, "Sign in again.")
    try:
        await run_in_threadpool(library_sync.sync_platform_for_user, saved["user_id"], platform)
    except Exception as sync_exc:
        logger.info("Initial profile sync skipped for %s (%s)", platform, type(sync_exc).__name__)
    return {"status": "connected", "platform": platform, "display_name": display_name}


def callback_url(platform):
    return f"{auth.PUBLIC_BASE_URL}/auth/game/{platform}/callback"


def _steam_return_to(state):
    return callback_url("steam") + "?" + urlencode({"state": state})


def _steam_url(state):
    return STEAM_ENDPOINT + "?" + urlencode({
        "openid.ns": OPENID, "openid.mode": "checkid_setup",
        "openid.return_to": _steam_return_to(state), "openid.realm": auth.PUBLIC_BASE_URL + "/",
        "openid.claimed_id": OPENID + "/identifier_select",
        "openid.identity": OPENID + "/identifier_select",
    })


@router.post("/api/accounts/{platform}/connect")
async def connect(platform: str, request: Request, user=Depends(auth.require_user)):
    available = _availability()
    if platform not in available:
        raise HTTPException(404, "Unknown platform.")
    if not available[platform] or not auth.valid_public_origin():
        raise HTTPException(503, "Profile connection unavailable.")
    session = request.cookies[auth.SESSION_COOKIE]
    state = await run_in_threadpool(db.create_link_flow, session, platform)
    if not state:
        raise HTTPException(401, "Sign in again.")
    try:
        url = _steam_url(state) if platform == "steam" else await game_oauth.start(
            request, platform, state, callback_url(platform)
        )
    except Exception as error:
        logger.warning("Game provider start failed (%s)", type(error).__name__)
        raise HTTPException(503, "Profile connection unavailable.") from None
    return {"url": url}


@router.post("/api/accounts/{platform}/sync")
def sync_account(platform: str, user=Depends(auth.require_user)):
    if platform not in _availability():
        raise HTTPException(404, "Unknown platform.")
    try:
        return library_sync.sync_platform_for_user(user["id"], platform)
    except library_sync.AccountNotLinkedError:
        raise HTTPException(409, f"Connect and verify your {platform} account first.") from None
    except PlatformPrivacyError:
        raise HTTPException(422, "Platform library unavailable. Check your profile visibility settings.") from None
    except PlatformAuthExpiredError:
        raise HTTPException(409, "Platform authorization expired. Reconnect your profile.") from None
    except PlatformUnavailableError:
        raise HTTPException(503, "Platform is temporarily unavailable.") from None


async def _steam_confirm(params):
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(STEAM_ENDPOINT, data={**params, "openid.mode": "check_authentication"})
        response.raise_for_status()
    return "is_valid:true" in response.text.splitlines()


async def verify_steam(request, state):
    fields = {k: v for k, v in request.query_params.items() if k.startswith("openid.")}
    claimed = fields.get("openid.claimed_id", "")
    subject = re.fullmatch(r"https?://steamcommunity\.com/openid/id/([0-9]{17})", claimed)
    signed = set(fields.get("openid.signed", "").split(","))
    if not (
        fields.get("openid.ns") == OPENID and fields.get("openid.mode") == "id_res"
        and fields.get("openid.op_endpoint") == STEAM_ENDPOINT and subject
        and fields.get("openid.identity") == claimed and fields.get("openid.return_to") == _steam_return_to(state)
        and SIGNED_FIELDS <= signed and fields.get("openid.sig") and fields.get("openid.assoc_handle")
    ):
        raise ValueError("Invalid Steam assertion")
    nonce = fields.get("openid.response_nonce", "")
    issued = datetime.strptime(nonce[:20], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if abs((datetime.now(timezone.utc) - issued).total_seconds()) > 600:
        raise ValueError("Expired Steam assertion")
    # The signed return_to contains the one-use database state, binding this assertion to this session.
    if not await _steam_confirm(fields):
        raise ValueError("Steam declined the assertion")
    return subject[1], subject[1]


@router.get("/auth/game/{platform}/callback", include_in_schema=False)
async def callback(platform: str, request: Request):
    result = "failed"
    session = request.cookies.get(auth.SESSION_COOKIE)
    state = request.query_params.get("state", "")
    if (
        session and platform in _availability() and re.fullmatch(r"[A-Za-z0-9_-]{43}", state)
        and len(request.query_params) == len(request.query_params.multi_items())
        and await run_in_threadpool(db.consume_link_flow, session, platform, state)
    ):
        try:
            access_token = refresh_token = expires_in = None
            if platform == "steam":
                subject, name = await verify_steam(request, state)
            else:
                verified = await game_oauth.verify(request, platform)
                if isinstance(verified, tuple):
                    subject, name = verified
                else:
                    subject = verified.subject
                    name = verified.display_name
                    access_token = verified.access_token
                    refresh_token = verified.refresh_token
                    expires_in = verified.expires_in
            if not isinstance(subject, str) or not subject.strip() or len(subject) > 512:
                raise ValueError("Invalid provider identity")
            saved = await run_in_threadpool(
                db.save_verified_account,
                session,
                platform,
                subject,
                name or subject,
                access_token,
                refresh_token,
                expires_in,
            )
            if saved:
                result = "connected"
                # Immediately synchronize the newly connected platform's game library.
                try:
                    await run_in_threadpool(library_sync.sync_platform_for_user, saved["user_id"], platform)
                except Exception as sync_exc:
                    logger.info("Initial library sync deferred for %s (%s)", platform, type(sync_exc).__name__)
        except Exception as error:
            logger.info("Game provider verification failed (%s)", type(error).__name__)
    return RedirectResponse(f"/?account_result={result}#profiles", status_code=303)
