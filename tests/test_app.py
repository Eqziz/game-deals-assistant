import os
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import psycopg
import pytest
import requests
from fastapi.testclient import TestClient
from psycopg import sql

from app import db, game_accounts, game_oauth, library_sync, main
from app.sources import libraries


@pytest.fixture(scope="session", autouse=True)
def isolated_database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL to a disposable PostgreSQL database")
    schema = "qa_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin, pytest.MonkeyPatch.context() as env:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            env.setenv("DATABASE_URL", url)
            env.setenv("PGOPTIONS", "-c search_path=" + schema)
            env.setenv("PUBLIC_BASE_URL", "https://testserver")
            env.setenv("SESSION_SECRET", "test-only-session-secret-" + "x" * 24)
            env.setenv("LIBRARY_SYNC_INTERVAL_SECONDS", "0")
            db.init_db()
            yield
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture
def client():
    with TestClient(main.app, base_url="https://testserver", headers={"Origin": "https://testserver"}) as browser:
        yield browser


def sign_in(client, subject):
    user = db.get_or_create_google_user(subject, subject + "@example.org", subject)
    client.cookies.set("gda_session", db.create_session(user["id"]))
    return user


DEAL = {
    "title": "Hades", "store_name": "Steam", "deal_url": "https://store.steampowered.com/app/1145360/",
    "sale_price": 4.99, "normal_price": 24.99, "savings": 80, "target_price": 4.99,
}


def test_public_endpoints(client, monkeypatch):
    monkeypatch.setattr(main, "fetch_stores", lambda: [{"store_id": "steam", "store_name": "Steam"}])
    monkeypatch.setattr(main, "fetch_catalog_deals", lambda **kw: {"deals": [DEAL.copy()], "next_page": 1, "unavailable_stores": []})
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/me").json() == {"authenticated": False, "user": None}
    assert client.get("/api/stores").json()["all"][-1]["store_name"] == "Steam"
    result = client.get("/api/deals").json()
    assert result["next_page"] == 1
    assert result["unavailable_stores"] == []
    assert result["deals"][0]["owned"] is False
    assert result["deals"][0]["is_favorite"] is False
    assert client.get("/api/deals?min_discount=80&max_discount=10").status_code == 400
    # Manual game addition endpoints are removed in favor of live platform sync.
    assert client.post("/api/owned-games/manual", json={"platform": "steam", "title": "Hades"}).status_code == 404


@pytest.mark.parametrize("method,url,body", [
    ("GET", "/api/favorites", None), ("GET", "/api/owned-games", None),
    ("GET", "/api/accounts", None), ("GET", "/api/accounts/providers", None),
    ("POST", "/api/favorites", DEAL),
    ("POST", "/api/accounts/steam/connect", None),
    ("POST", "/api/accounts/xbox/profile", {"identifier": "GamerTag"}),
    ("POST", "/api/accounts/steam/sync", None),
    ("POST", "/api/library/sync", {}),
    ("DELETE", "/api/accounts/1", None),
    ("POST", "/api/steam/sync", {}),
])
def test_personal_actions_require_login(client, method, url, body):
    assert client.request(method, url, json=body).status_code == 401


def test_account_isolation_and_second_device(client):
    owner = "owner-" + uuid4().hex
    sign_in(client, owner)
    assert client.get("/api/me").json()["user"]["email"] == owner + "@example.org"
    assert client.post("/api/favorites", json=DEAL).is_success
    favorite = client.get("/api/favorites").json()[0]
    assert favorite["target_price"] == 4.99
    session_tok = client.cookies.get("gda_session")
    saved = db.save_verified_account(session_tok, "steam", "76561198000000001", "OwnerSteam")
    db.reconcile_platform_library(saved["user_id"], "steam", "76561198000000001", [
        {"platform_game_id": "1145360", "title": "Hades", "playtime_minutes": 45},
    ])
    game = client.get("/api/owned-games").json()[0]

    sign_in(client, uuid4().hex)
    assert client.get("/api/favorites").json() == []
    assert client.get("/api/owned-games").json() == []
    assert client.delete(f"/api/favorites/{favorite['id']}").status_code == 404
    assert client.post("/api/favorites", json={**DEAL, "target_price": 1}).is_success
    assert client.post("/api/favorites/delete-by-url", json={"deal_url": DEAL["deal_url"]}).is_success

    sign_in(client, owner)
    assert client.get("/api/favorites").json()[0]["target_price"] == 4.99
    assert client.get("/api/owned-games").json()[0]["id"] == game["id"]
    assert client.delete(f"/api/favorites/{favorite['id']}").is_success


def test_multiplatform_library_sync_and_reconciliation(client, monkeypatch):
    owner = uuid4().hex
    sign_in(client, owner)

    monkeypatch.setenv("GOG_CLIENT_ID", "gog-client")
    monkeypatch.setenv("GOG_CLIENT_SECRET", "gog-secret")

    providers = client.get("/api/accounts/providers").json()
    assert any(p["platform"] == "steam" and p["available"] is True and p["mode"] == "openid" for p in providers)
    assert any(p["platform"] == "gog" and p["available"] is True and p["mode"] == "oauth" for p in providers)
    assert any(p["platform"] == "xbox" and p["available"] is True and p["mode"] == "profile" for p in providers)

    # Connect Xbox by profile handle when OAuth env keys are not configured
    xbox_resp = client.post("/api/accounts/xbox/profile", json={"identifier": "XboxHero"})
    assert xbox_resp.is_success
    assert xbox_resp.json()["display_name"] == "XboxHero"

    steam_remote = [
        {"platform": "steam", "platform_game_id": "1145360", "title": "Hades", "playtime_minutes": 30},
        {"platform": "steam", "platform_game_id": "504230", "title": "Celeste", "playtime_minutes": 90},
    ]
    gog_remote = [
        {"platform": "gog", "platform_game_id": "1207658924", "title": "The Witcher 3: Wild Hunt", "playtime_minutes": 0},
    ]

    def fake_fetch(platform, account):
        if platform == "steam":
            return list(steam_remote)
        if platform == "gog":
            assert account["access_token"] == "gog-access-1"
            return list(gog_remote)
        return []

    monkeypatch.setattr(library_sync, "fetch_platform_library", fake_fetch)

    # 1. Connect Steam -> automatically imports Steam library on callback
    start = client.post("/api/accounts/steam/connect")
    assert start.status_code == 200
    return_to = parse_qs(urlsplit(start.json()["url"]).query)["openid.return_to"][0]
    steam_state = parse_qs(urlsplit(return_to).query)["state"][0]

    async def fake_verify_steam(request, st):
        assert st == steam_state
        return "76561198000000099", "SteamHero"

    monkeypatch.setattr(game_accounts, "verify_steam", fake_verify_steam)
    cb = client.get(f"/auth/game/steam/callback?state={steam_state}", follow_redirects=False)
    assert cb.headers["location"] == "/?account_result=connected#profiles"

    # 2. Connect GOG via OAuth -> stores encrypted tokens and automatically imports GOG library
    gog_start = client.post("/api/accounts/gog/connect")
    assert gog_start.status_code == 200
    gog_state = parse_qs(urlsplit(gog_start.json()["url"]).query)["state"][0]

    async def fake_verify_gog(request, platform):
        assert platform == "gog"
        return game_oauth.OAuthAccount(
            subject="gog-user-42",
            display_name="GogHero",
            access_token="gog-access-1",
            refresh_token="gog-refresh-1",
            expires_in=3600,
        )

    monkeypatch.setattr(game_oauth, "verify", fake_verify_gog)
    gog_cb = client.get(f"/auth/game/gog/callback?state={gog_state}&code=ok", follow_redirects=False)
    assert gog_cb.headers["location"] == "/?account_result=connected#profiles"

    accounts = client.get("/api/accounts").json()
    assert len(accounts) == 3
    assert all("access_token" not in a and "encrypted_access_token" not in a for a in accounts)

    owned = client.get("/api/owned-games").json()
    assert {g["title"] for g in owned} == {"Hades", "Celeste", "The Witcher 3: Wild Hunt"}

    # 3. Platform-side change: Celeste refunded on Steam, Hades playtime increased, Cyberpunk bought on GOG
    steam_remote[:] = [
        {"platform": "steam", "platform_game_id": "1145360", "title": "Hades", "playtime_minutes": 240},
    ]
    gog_remote.append(
        {"platform": "gog", "platform_game_id": "1274966284", "title": "Cyberpunk 2077", "playtime_minutes": 0}
    )

    sync_resp = client.post("/api/library/sync", json={"if_stale_seconds": 0})
    assert sync_resp.is_success
    body = sync_resp.json()
    assert set(body["synced_platforms"]) == {"steam", "gog"}
    assert body["removed_count"] == 1
    assert body["games_count"] == 3

    updated_owned = client.get("/api/owned-games").json()
    assert {g["title"] for g in updated_owned} == {"Hades", "The Witcher 3: Wild Hunt", "Cyberpunk 2077"}
    hades = next(g for g in updated_owned if g["title"] == "Hades")
    assert hades["playtime_minutes"] == 240

    # 4. Unlinking GOG removes only GOG games from library while keeping Steam games
    gog_acc = next(a for a in accounts if a["platform"] == "gog")
    assert client.delete(f"/api/accounts/{gog_acc['id']}").is_success
    after_unlink = client.get("/api/owned-games").json()
    assert [g["title"] for g in after_unlink] == ["Hades"]


def test_cross_origin_and_revocation(client):
    sign_in(client, uuid4().hex)
    token = client.cookies.get("gda_session")
    assert client.post("/api/favorites", json=DEAL, headers={"Origin": "https://elsewhere.example"}).status_code == 403
    assert client.post("/auth/logout").is_success
    client.cookies.clear()
    client.cookies.set("gda_session", token)
    assert client.get("/api/favorites").status_code == 401


def test_upstream_failures_are_retryable_and_private(client, monkeypatch, caplog):
    sign_in(client, uuid4().hex)
    db.save_verified_account(client.cookies.get("gda_session"), "steam", "76561198000000000", "Player")

    def unavailable_platform(*args, **kwargs):
        raise libraries.PlatformUnavailableError("private-upstream-marker")

    def unavailable_catalog(*args, **kwargs):
        raise requests.ConnectionError("private-upstream-marker")

    monkeypatch.setattr(library_sync, "fetch_platform_library", unavailable_platform)
    response = client.post("/api/steam/sync", json={})
    assert response.status_code == 503
    batch = client.post("/api/library/sync", json={})
    assert batch.status_code == 503

    monkeypatch.setattr(main, "fetch_catalog_deals", unavailable_catalog)
    catalog = client.get("/api/deals?source=steam")
    assert catalog.status_code == 503
    assert "private-upstream-marker" not in response.text + batch.text + catalog.text + caplog.text
    monkeypatch.setattr(main, "fetch_catalog_deals", lambda **kw: {"deals": [], "next_page": None, "unavailable_stores": []})
    assert client.get("/api/deals?source=steam").json() == {"deals": [], "next_page": None, "unavailable_stores": []}


def test_google_login_round_trip(client, monkeypatch):
    from app import auth
    from fastapi.responses import RedirectResponse

    monkeypatch.setattr(auth, "_configured", lambda: True)
    monkeypatch.setattr(auth, "PUBLIC_BASE_URL", "https://testserver")
    subject = uuid4().hex

    async def provider_redirect(request, callback_url):
        assert callback_url == "https://testserver/auth/callback"
        return RedirectResponse("https://accounts.google.com/")

    async def verified_response(request):
        return {"userinfo": {"sub": subject, "email": "player@example.org", "email_verified": True, "name": "Player"}}

    monkeypatch.setattr(auth.google, "authorize_redirect", provider_redirect)
    monkeypatch.setattr(auth.google, "authorize_access_token", verified_response)
    start = client.get("/auth/login", params={"next": "/#favorites"}, follow_redirects=False)
    assert start.headers["location"] == "https://accounts.google.com/"
    completed = client.get("/auth/callback", follow_redirects=False)
    assert completed.headers["location"] == "/#favorites"
    cookie = next(c for c in completed.headers.get_list("set-cookie") if c.startswith("gda_session="))
    assert all(flag in cookie.lower() for flag in ("httponly", "secure", "samesite=lax"))
    assert client.get("/api/me").json()["user"]["name"] == "Player"

    async def rejected_response(request):
        raise ValueError("invalid provider response")

    monkeypatch.setattr(auth.google, "authorize_access_token", rejected_response)
    client.get("/auth/login", follow_redirects=False)
    rejected = client.get("/auth/callback", follow_redirects=False)
    assert rejected.headers["location"] == "/?auth_error=failed"
    assert all(not c.startswith("gda_session=") for c in rejected.headers.get_list("set-cookie"))


def test_migration_is_repeatable_and_subject_is_stable():
    subject = uuid4().hex
    user = db.get_or_create_google_user(subject, "first@example.org", "Original")
    db.init_db()
    updated = db.get_or_create_google_user(subject, "new@example.org", "New")
    assert updated["id"] == user["id"]
    assert updated["email"] == "new@example.org"
