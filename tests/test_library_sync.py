"""Unit tests for multi-platform library fetchers, XML fallback, and OAuth token refresh."""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import requests

from app import db, game_oauth, library_sync
from app.sources import libraries, steam


class _FakeResp:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("GET", "https://example.org")
            raise httpx.HTTPStatusError("err", request=req, response=httpx.Response(self.status_code, request=req))


def test_steam_public_xml_fallback(monkeypatch):
    monkeypatch.delenv("STEAM_API_KEY", raising=False)
    xml_payload = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
    <gamesList>
        <steamID64>76561198000000001</steamID64>
        <games>
            <game>
                <appID>1091500</appID>
                <name><![CDATA[Cyberpunk 2077]]></name>
                <hoursOnRecord>1,234.5</hoursOnRecord>
            </game>
            <game>
                <appID>1145360</appID>
                <name><![CDATA[Hades]]></name>
            </game>
        </games>
    </gamesList>
    """

    class _ReqResp:
        text = xml_payload

        def raise_for_status(self):
            return None

    monkeypatch.setattr(requests, "get", lambda *a, **kw: _ReqResp())
    games = steam.fetch_owned_steam_games("76561198000000001")
    assert games == [
        {"platform": "steam", "platform_game_id": "1091500", "title": "Cyberpunk 2077", "playtime_minutes": 74070},
        {"platform": "steam", "platform_game_id": "1145360", "title": "Hades", "playtime_minutes": 0},
    ]


def test_steam_private_xml_raises(monkeypatch):
    monkeypatch.delenv("STEAM_API_KEY", raising=False)

    class _ReqResp:
        text = "<gamesList><privacyState>private</privacyState></gamesList>"

        def raise_for_status(self):
            return None

    monkeypatch.setattr(requests, "get", lambda *a, **kw: _ReqResp())
    with pytest.raises(steam.PrivateSteamLibrary):
        steam.fetch_owned_steam_games("76561198000000001")


def test_steam_html_gameslist_fallback(monkeypatch):
    monkeypatch.delenv("STEAM_API_KEY", raising=False)

    class _ReqResp:
        text = (
            '<!DOCTYPE html><html><body>'
            '<div id="gameslist_config" data-profile-gameslist=\'{"rgGames":[{"appid":620,"name":"Portal 2","hours_forever":"12.5"}]}\'></div>'
            '</body></html>'
        )

        def raise_for_status(self):
            return None

    monkeypatch.setattr(requests, "get", lambda *a, **kw: _ReqResp())
    games = steam.fetch_owned_steam_games("76561198000000001")
    assert games == [
        {"platform": "steam", "platform_game_id": "620", "title": "Portal 2", "playtime_minutes": 750},
    ]


def test_gog_and_epic_library_pagination(monkeypatch):
    gog_pages = {
        1: {"totalPages": 2, "products": [{"id": 101, "title": "Witcher 3"}]},
        2: {"totalPages": 2, "products": [{"id": 102, "title": "Disco Elysium"}]},
    }
    epic_calls = []

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None, headers=None):
            if "gog.com" in url:
                return _FakeResp(200, gog_pages[params["page"]])
            if "epicgames.com" in url:
                epic_calls.append(params.get("cursor"))
                if not params.get("cursor"):
                    return _FakeResp(200, {
                        "records": [{"catalogItemId": "ep1", "metadata": {"title": "Alan Wake 2"}, "playtimeMinutes": 95}],
                        "responseMetadata": {"nextCursor": "c2"},
                    })
                return _FakeResp(200, {
                    "records": [{"appName": "ep2", "sandboxName": "Control"}],
                    "responseMetadata": {},
                })
            raise AssertionError(url)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    gog_games = libraries.fetch_gog_library({"access_token": "tok"})
    assert [g["title"] for g in gog_games] == ["Witcher 3", "Disco Elysium"]

    epic_games = libraries.fetch_epic_library({"access_token": "tok"})
    assert epic_calls == [None, "c2"]
    assert epic_games == [
        {"platform": "epic", "platform_game_id": "ep1", "title": "Alan Wake 2", "playtime_minutes": 95},
        {"platform": "epic", "platform_game_id": "ep2", "title": "Control", "playtime_minutes": 0},
    ]


def test_sync_refreshes_expired_oauth_token_and_reconciles(monkeypatch):
    account = {
        "id": 12,
        "user_id": 5,
        "platform": "gog",
        "platform_user_id": "gog-55",
        "access_token": "expired-token",
        "refresh_token": "valid-refresh",
        "token_expires_at": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token_updates = []
    reconciled = []

    def fake_fetch(platform, acc):
        if acc["access_token"] == "expired-token":
            raise libraries.PlatformAuthExpiredError("401")
        assert acc["access_token"] == "fresh-token"
        return [{"platform": "gog", "platform_game_id": "77", "title": "Baldur's Gate 3", "playtime_minutes": 0}]

    monkeypatch.setattr(library_sync, "fetch_platform_library", fake_fetch)
    monkeypatch.setattr(
        game_oauth,
        "refresh_access_token",
        lambda platform, rtok: {"access_token": "fresh-token", "refresh_token": "new-refresh", "expires_in": 3600},
    )
    monkeypatch.setattr(db, "update_account_tokens", lambda *args: token_updates.append(args))
    monkeypatch.setattr(
        db,
        "reconcile_platform_library",
        lambda **kw: reconciled.append(kw) or {"games_count": 1, "removed_count": 2},
    )

    result = library_sync.sync_single_account(account)
    assert token_updates == [(12, "fresh-token", "new-refresh", 3600)]
    assert len(reconciled) == 1
    assert result == {"platform": "gog", "games_count": 1, "removed_count": 2}


def test_fernet_token_encryption_round_trip(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "unit-test-secret-" + "z" * 32)
    encrypted = db._encrypt_token("super-secret-oauth-token")
    assert encrypted != "super-secret-oauth-token"
    assert db._decrypt_token(encrypted) == "super-secret-oauth-token"
    monkeypatch.setenv("SESSION_SECRET", "rotated-secret-" + "y" * 32)
    assert db._decrypt_token(encrypted) is None


def test_all_platforms_supported_for_oauth_and_sync():
    oauth_platforms = set(game_oauth.providers().keys())
    expected_oauth = {"epic", "gog", "xbox", "battlenet", "itch", "ea", "ubisoft", "playstation", "nintendo"}
    assert expected_oauth <= oauth_platforms
    assert {"steam", *expected_oauth} <= set(libraries.SYNCABLE_PLATFORMS)
    assert {"steam", *expected_oauth} <= set(libraries._FETCHERS.keys())
