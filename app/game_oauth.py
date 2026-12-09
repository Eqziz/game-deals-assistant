"""OAuth 2.0 direct profile connection and token refresh for gaming platforms."""

from dataclasses import dataclass
import os
from urllib.parse import urlencode

import httpx


@dataclass(frozen=True)
class OAuthAccount:
    subject: str
    display_name: str
    access_token: str | None = None
    refresh_token: str | None = None
    expires_in: int | None = None


_PROVIDERS = {
    "epic": {
        "client_id_env": "EPIC_CLIENT_ID",
        "client_secret_env": "EPIC_CLIENT_SECRET",
        "authorize_url": "https://www.epicgames.com/id/authorize",
        "token_url": "https://api.epicgames.dev/epic/oauth/v2/token",
        "userinfo_url": "https://api.epicgames.dev/epic/oauth/v2/userInfo",
        "scope": "basic_profile",
        "basic_auth": True,
        "id_field": "sub",
        "name_field": "preferred_username",
    },
    "gog": {
        "client_id_env": "GOG_CLIENT_ID",
        "client_secret_env": "GOG_CLIENT_SECRET",
        "authorize_url": "https://auth.gog.com/auth",
        "token_url": "https://auth.gog.com/token",
        "userinfo_url": "https://embed.gog.com/userData.json",
        "scope": "",
        "basic_auth": False,
        "id_field": "userId",
        "name_field": "username",
    },
    "xbox": {
        "client_id_env": "XBOX_CLIENT_ID",
        "client_secret_env": "XBOX_CLIENT_SECRET",
        "authorize_url": "https://login.live.com/oauth20_authorize.srf",
        "token_url": "https://login.live.com/oauth20_token.srf",
        "userinfo_url": "https://apis.live.net/v5.0/me",
        "scope": "XboxLive.signin XboxLive.offline_access",
        "basic_auth": False,
        "id_field": "id",
        "name_field": "name",
    },
    "battlenet": {
        "client_id_env": "BATTLENET_CLIENT_ID",
        "client_secret_env": "BATTLENET_CLIENT_SECRET",
        "authorize_url": "https://oauth.battle.net/authorize",
        "token_url": "https://oauth.battle.net/token",
        "userinfo_url": "https://oauth.battle.net/userinfo",
        "scope": "openid",
        "basic_auth": True,
        "id_field": "sub",
        "name_field": "battletag",
    },
    "itch": {
        "client_id_env": "ITCH_CLIENT_ID",
        "client_secret_env": "ITCH_CLIENT_SECRET",
        "authorize_url": "https://itch.io/user/oauth",
        "token_url": "https://itch.io/api/1/oauth/token",
        "userinfo_url": "https://itch.io/api/1/jwt/me",
        "scope": "profile:me profile:games",
        "basic_auth": False,
        "id_field": "id",
        "name_field": "username",
    },
    "ea": {
        "client_id_env": "EA_CLIENT_ID",
        "client_secret_env": "EA_CLIENT_SECRET",
        "authorize_url": "https://accounts.ea.com/connect/auth",
        "token_url": "https://accounts.ea.com/connect/token",
        "userinfo_url": "https://accounts.ea.com/connect/userinfo",
        "scope": "basic.identity basic.persona",
        "basic_auth": False,
        "id_field": "pid_id",
        "name_field": "display_name",
    },
    "ubisoft": {
        "client_id_env": "UBISOFT_CLIENT_ID",
        "client_secret_env": "UBISOFT_CLIENT_SECRET",
        "authorize_url": "https://connect.ubisoft.com/oauth2/authorize",
        "token_url": "https://connect.ubisoft.com/oauth2/token",
        "userinfo_url": "https://public-ubiservices.ubi.com/v3/profiles/me",
        "scope": "openid profile",
        "basic_auth": True,
        "id_field": "userId",
        "name_field": "nameOnPlatform",
    },
    "playstation": {
        "client_id_env": "PLAYSTATION_CLIENT_ID",
        "client_secret_env": "PLAYSTATION_CLIENT_SECRET",
        "authorize_url": "https://ca.account.sony.com/api/authz/v3/oauth/authorize",
        "token_url": "https://ca.account.sony.com/api/authz/v3/oauth/token",
        "userinfo_url": "https://m.np.playstation.com/api/userProfile/v1/internal/users/me/profiles",
        "scope": "psn:s2s openid",
        "basic_auth": True,
        "id_field": "accountId",
        "name_field": "onlineId",
    },
    "nintendo": {
        "client_id_env": "NINTENDO_CLIENT_ID",
        "client_secret_env": "NINTENDO_CLIENT_SECRET",
        "authorize_url": "https://accounts.nintendo.com/connect/1.0.0/authorize",
        "token_url": "https://accounts.nintendo.com/connect/1.0.0/api/token",
        "userinfo_url": "https://api.accounts.nintendo.com/2.0.0/users/me",
        "scope": "openid user",
        "basic_auth": False,
        "id_field": "id",
        "name_field": "nickname",
    },
}


def _credentials(platform: str) -> tuple[str, str]:
    cfg = _PROVIDERS[platform]
    return (
        os.environ.get(cfg["client_id_env"], "").strip(),
        os.environ.get(cfg["client_secret_env"], "").strip(),
    )


def providers() -> dict[str, bool]:
    """Return availability map for all configured OAuth gaming platforms."""
    return {
        platform: bool(all(_credentials(platform)))
        for platform in _PROVIDERS
    }


async def start(request, platform: str, state: str, redirect_uri: str) -> str:
    """Build the provider OAuth2 authorization URL."""
    if platform not in _PROVIDERS:
        raise ValueError(f"Unsupported platform: {platform}")
    client_id, client_secret = _credentials(platform)
    if not (client_id and client_secret):
        raise RuntimeError(f"OAuth not configured for {platform}")

    cfg = _PROVIDERS[platform]
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "state": state,
    }
    if cfg["scope"]:
        params["scope"] = cfg["scope"]
    return cfg["authorize_url"] + "?" + urlencode(params)


def _extract_profile(cfg: dict, profile: dict, token_data: dict) -> tuple[str, str]:
    # itch.io wraps user profile under {"user": {...}}
    user_obj = profile.get("user") if isinstance(profile.get("user"), dict) else profile
    subject = str(
        user_obj.get(cfg["id_field"])
        or user_obj.get("account_id")
        or token_data.get("account_id")
        or token_data.get("user_id")
        or ""
    ).strip()
    if not subject:
        raise ValueError("Provider did not return a user identifier")
    display_name = str(
        user_obj.get(cfg["name_field"])
        or user_obj.get("display_name")
        or user_obj.get("displayName")
        or subject
    ).strip()
    return subject, display_name


async def verify(request, platform: str) -> OAuthAccount:
    """Exchange authorization code for tokens and fetch verified identity."""
    if platform not in _PROVIDERS:
        raise ValueError(f"Unsupported platform: {platform}")
    code = request.query_params.get("code", "").strip()
    if not code:
        raise ValueError("Missing OAuth authorization code")

    client_id, client_secret = _credentials(platform)
    if not (client_id and client_secret):
        raise RuntimeError(f"OAuth not configured for {platform}")

    cfg = _PROVIDERS[platform]
    redirect_uri = str(request.url).split("?", 1)[0]

    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
    }
    auth = (client_id, client_secret) if cfg["basic_auth"] else None
    if not cfg["basic_auth"]:
        form["client_id"] = client_id
        form["client_secret"] = client_secret

    async with httpx.AsyncClient(timeout=15) as client:
        token_resp = await client.post(
            cfg["token_url"],
            data=form,
            auth=auth,
            headers={"Accept": "application/json"},
        )
        token_resp.raise_for_status()
        token_data = token_resp.json()
        access_token = token_data.get("access_token")
        if not access_token:
            raise ValueError("Missing access token from provider")

        user_resp = await client.get(
            cfg["userinfo_url"],
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/json",
            },
        )
        user_resp.raise_for_status()
        profile = user_resp.json()

    subject, display_name = _extract_profile(cfg, profile, token_data)
    expires_raw = token_data.get("expires_in")
    expires_in = int(expires_raw) if isinstance(expires_raw, (int, float, str)) and str(expires_raw).isdigit() else None
    refresh_tok = token_data.get("refresh_token")

    return OAuthAccount(
        subject=subject,
        display_name=display_name,
        access_token=str(access_token),
        refresh_token=str(refresh_tok) if refresh_tok else None,
        expires_in=expires_in,
    )


def refresh_access_token(platform: str, refresh_token_value: str) -> dict:
    """Synchronously refresh an expired OAuth2 access token."""
    if platform not in _PROVIDERS:
        raise ValueError(f"Unsupported platform: {platform}")
    client_id, client_secret = _credentials(platform)
    if not (client_id and client_secret):
        raise RuntimeError(f"OAuth not configured for {platform}")

    cfg = _PROVIDERS[platform]
    form = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token_value,
    }
    auth = (client_id, client_secret) if cfg["basic_auth"] else None
    if not cfg["basic_auth"]:
        form["client_id"] = client_id
        form["client_secret"] = client_secret

    with httpx.Client(timeout=15) as client:
        resp = client.post(
            cfg["token_url"],
            data=form,
            auth=auth,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        data = resp.json()

    access_token = data.get("access_token")
    if not access_token:
        raise ValueError("Token refresh did not return an access token")
    expires_raw = data.get("expires_in")
    expires_in = int(expires_raw) if isinstance(expires_raw, (int, float, str)) and str(expires_raw).isdigit() else None
    new_refresh = data.get("refresh_token")
    return {
        "access_token": str(access_token),
        "refresh_token": str(new_refresh) if new_refresh else None,
        "expires_in": expires_in,
    }
