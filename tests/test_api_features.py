"""Unit and PostgreSQL integration tests for M4 FastAPI routes & middleware."""

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from conftest import sign_in
from fastapi.testclient import TestClient
import pytest

from app import db, library_sync, main, notifications


def _api_client() -> TestClient:
    """Create a non-lifespan TestClient for pure mocked unit tests (no DB)."""
    return TestClient(
        main.app,
        base_url="https://testserver",
        headers={"Origin": "https://testserver"},
    )


# ---------------------------------------------------------------------------
# Mocked Unit Tests (no PostgreSQL required; run with `-k "not db"`)
# ---------------------------------------------------------------------------


def test_lifespan_starts_and_stops_sync_and_alerts_workers(monkeypatch):
    started = []
    cancelled = []

    monkeypatch.setattr(main, "init_db", lambda: started.append("init_db"))

    async def fake_sync_worker(stop_event):
        started.append("sync")
        try:
            await stop_event.wait()
        except asyncio.CancelledError:
            cancelled.append("sync")
            raise

    async def fake_alerts_worker(stop_event):
        started.append("alerts")
        try:
            await stop_event.wait()
        except asyncio.CancelledError:
            cancelled.append("alerts")
            raise

    monkeypatch.setattr(library_sync, "periodic_sync_worker", fake_sync_worker)
    monkeypatch.setattr(notifications, "periodic_alerts_worker", fake_alerts_worker)

    async def _run():
        async with main.lifespan(main.app):
            await asyncio.sleep(0)
            assert "init_db" in started
            assert "sync" in started
            assert "alerts" in started

    asyncio.run(_run())
    assert set(cancelled) <= {"sync", "alerts"}


def test_deals_region_currency_validation_and_minimal_dict_compat(monkeypatch):
    client = _api_client()

    # Invalid region/currency -> HTTP 400
    assert client.get("/api/deals?region=EU").status_code == 400
    assert client.get("/api/deals?region=US&currency=EUR").status_code == 400

    # Legacy fake fetch function that does NOT accept region or currency params
    captured_calls = []

    def legacy_fake_fetch(
        min_discount=10,
        max_discount=100,
        store_id=None,
        title=None,
        max_price=None,
        free_only=False,
        page=0,
        page_size=60,
    ):
        captured_calls.append({"store_id": store_id, "page": page})
        return {
            "deals": [
                {
                    "title": "Hades",
                    "store_name": "Steam",
                    "deal_url": "https://store.steampowered.com/app/1145360/",
                    "sale_price": 4.99,
                    "normal_price": 24.99,
                    "savings": 80,
                }
            ],
            "next_page": 1,
            "unavailable_stores": [],
        }

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "fetch_catalog_deals", legacy_fake_fetch)

    res = client.get("/api/deals?region=US")
    assert res.status_code == 200
    body = res.json()
    assert set(body.keys()) == {"deals", "next_page", "unavailable_stores"}
    assert len(captured_calls) == 1
    deal = body["deals"][0]
    assert deal["store_id"] == "steam"
    assert deal["region"] == "US"
    assert deal["currency"] == "USD"
    assert deal["sale_price_minor"] == 499
    assert deal["normal_price_minor"] == 2499
    assert deal["historical_low_minor"] is None
    assert deal["is_historical_low"] is False
    assert deal["false_discount"] is False
    assert deal["owned"] is False
    assert deal["is_favorite"] is False

    # Transient DB error during observation recording does NOT break public /api/deals
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused/test")
    monkeypatch.setattr(
        db,
        "record_catalog_observations",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("db down")),
    )
    res_resilient = client.get("/api/deals?region=US")
    assert res_resilient.status_code == 200
    assert res_resilient.json()["deals"][0]["title"] == "Hades"

    # Batched observation enrichment populates historical low & false discount
    seen_args = []

    def fake_kz_fetch(**kwargs):
        seen_args.append((kwargs.get("region"), kwargs.get("currency")))
        return {
            "deals": [
                {
                    "title": "Hades",
                    "store_id": "steam",
                    "store_name": "Steam",
                    "platform_game_id": "1145360",
                    "deal_url": "https://store.steampowered.com/app/1145360/",
                    "region": "KZ",
                    "currency": "KZT",
                    "sale_price_minor": 320000,
                    "normal_price_minor": 640000,
                    "sale_price": 3200.0,
                    "normal_price": 6400.0,
                    "savings": 50,
                }
            ],
            "next_page": None,
            "unavailable_stores": [],
        }

    def fake_record_obs(deals_arg, default_region="US", default_currency=None):
        assert default_region == "KZ"
        assert default_currency == "KZT"
        return {
            "product_ids": {("steam", "1145360"): 77},
            "enrichments": {
                ("steam", "1145360", "KZ", "KZT"): {
                    "product_id": 77,
                    "region": "KZ",
                    "currency": "KZT",
                    "historical_low_minor": 320000,
                    "historical_low": 3200.0,
                    "is_historical_low": True,
                    "false_discount": True,
                    "false_discount_details": {
                        "previous_regular_price_minor": 480000,
                        "current_regular_price_minor": 640000,
                        "previous_regular_price": 4800.0,
                        "current_regular_price": 6400.0,
                        "increase_percent": 33.33,
                        "lookback_days": 90,
                    },
                }
            },
            "observations": {},
        }

    monkeypatch.setattr(main, "fetch_catalog_deals", fake_kz_fetch)
    monkeypatch.setattr(db, "record_catalog_observations", fake_record_obs)

    res_kz = client.get("/api/deals?region=KZ")
    assert res_kz.status_code == 200
    assert seen_args == [("KZ", "KZT")]
    kz_deal = res_kz.json()["deals"][0]
    assert kz_deal["product_id"] == 77
    assert kz_deal["region"] == "KZ"
    assert kz_deal["currency"] == "KZT"
    assert kz_deal["historical_low_minor"] == 320000
    assert kz_deal["historical_low"] == 3200.0
    assert kz_deal["is_historical_low"] is True
    assert kz_deal["false_discount"] is True
    assert kz_deal["false_discount_details"]["previous_regular_price_minor"] == 480000


def test_favorites_validation_minor_units_and_region_delete(monkeypatch):
    client = _api_client()
    fake_user = {"id": 5, "email": "u@example.org", "name": "User"}
    monkeypatch.setattr(db, "get_session_user", lambda tok: fake_user if tok == "tok" else None)
    client.cookies.set("gda_session", "tok")

    # Missing both sale_price and sale_price_minor -> HTTP 422 (never saved as 0/free)
    missing_price_resp = client.post(
        "/api/favorites",
        json={
            "title": "Coming Soon Game",
            "store_name": "Steam",
            "deal_url": "https://store.steampowered.com/app/999001/",
            "region": "KZ",
            "currency": "KZT",
        },
    )
    assert missing_price_resp.status_code == 422

    captured_add = []

    def fake_add_favorite(**kwargs):
        captured_add.append(kwargs)
        return {
            "id": 91,
            "user_id": kwargs["user_id"],
            "product_id": 15,
            "store_id": kwargs["store_id"] or "steam",
            "platform_game_id": kwargs["platform_game_id"] or "1145360",
            "title": kwargs["title"],
            "store_name": kwargs["store_name"],
            "deal_url": kwargs["deal_url"],
            "region": kwargs["region"],
            "currency": kwargs["currency"],
            "sale_price_minor": kwargs["sale_price_minor"],
            "normal_price_minor": kwargs["normal_price_minor"],
            "target_price_minor": kwargs["target_price_minor"],
            "savings": kwargs["savings"],
            "created_at": "2026-12-12T00:00:00+00:00",
        }

    monkeypatch.setattr(main, "add_favorite", fake_add_favorite)

    # Minor-unit save with omitted normal_price & savings defaults cleanly
    resp = client.post(
        "/api/favorites",
        json={
            "title": "Hades",
            "store_name": "Steam",
            "store_id": "steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
            "sale_price_minor": 250050,
            "target_price_minor": 150000,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "saved"
    assert body["region"] == "KZ"
    assert body["currency"] == "KZT"
    assert body["sale_price_minor"] == 250050
    assert body["normal_price_minor"] == 250050
    assert body["target_price_minor"] == 150000
    assert body["sale_price"] == 2500.5
    assert body["target_price"] == 1500.0
    assert captured_add[0]["normal_price_minor"] == 250050

    # Explicit free (sale_price_minor=0) is accepted
    free_resp = client.post(
        "/api/favorites",
        json={
            "title": "Freebie",
            "store_name": "Epic Games Store",
            "deal_url": "https://store.epicgames.com/en-US/p/freebie",
            "sale_price_minor": 0,
        },
    )
    assert free_resp.status_code == 200
    assert free_resp.json()["sale_price_minor"] == 0

    # Delete by URL preserves region/currency when provided, None for legacy callers
    deleted_calls = []

    def fake_delete_by_url(deal_url, user_id, region=None, currency=None):
        deleted_calls.append((deal_url, user_id, region, currency))
        return True

    monkeypatch.setattr(main, "delete_favorite_by_url", fake_delete_by_url)

    r1 = client.post(
        "/api/favorites/delete-by-url",
        json={
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
        },
    )
    assert r1.status_code == 200
    assert r1.json() == {"status": "deleted"}

    r2 = client.post(
        "/api/favorites/delete-by-url",
        json={"deal_url": "https://store.steampowered.com/app/1145360/"},
    )
    assert r2.status_code == 200
    assert deleted_calls == [
        ("https://store.steampowered.com/app/1145360/", 5, "KZ", "KZT"),
        ("https://store.steampowered.com/app/1145360/", 5, None, None),
    ]


def test_price_history_endpoints_single_point_multipoint_and_false_discount(monkeypatch):
    client = _api_client()

    assert client.get("/api/products/1/price-history?region=EU").status_code == 400
    assert client.get("/api/price-history?region=US&currency=EUR&external_id=1").status_code == 400
    assert client.get("/api/price-history").status_code == 400

    single_payload = {
        "product_id": 10,
        "region": "KZ",
        "currency": "KZT",
        "points": [
            {
                "final_price_minor": 250000,
                "regular_price_minor": 500000,
                "final_price": 2500.0,
                "regular_price": 5000.0,
                "discount_percent": 50.0,
                "valid_from": "2026-12-01T00:00:00+00:00",
                "valid_to": None,
            }
        ],
        "point_count": 1,
        "single_point": True,
        "historical_low_minor": 250000,
        "historical_low": 2500.0,
        "is_historical_low": True,
        "false_discount": False,
        "false_discount_details": None,
    }
    multi_payload = {
        "product_id": 10,
        "region": "US",
        "currency": "USD",
        "points": [
            {
                "final_price_minor": 1999,
                "regular_price_minor": 1999,
                "final_price": 19.99,
                "regular_price": 19.99,
                "discount_percent": 0.0,
                "valid_from": "2026-11-01T00:00:00+00:00",
                "valid_to": "2026-12-01T00:00:00+00:00",
            },
            {
                "final_price_minor": 1999,
                "regular_price_minor": 2999,
                "final_price": 19.99,
                "regular_price": 29.99,
                "discount_percent": 33.0,
                "valid_from": "2026-12-01T00:00:00+00:00",
                "valid_to": None,
            },
        ],
        "point_count": 2,
        "single_point": False,
        "historical_low_minor": 1999,
        "historical_low": 19.99,
        "is_historical_low": True,
        "false_discount": True,
        "false_discount_details": {
            "previous_regular_price_minor": 1999,
            "current_regular_price_minor": 2999,
            "previous_regular_price": 19.99,
            "current_regular_price": 29.99,
            "increase_percent": 50.03,
            "lookback_days": 90,
        },
    }

    def fake_get_history(pid, region="US", currency=None):
        if pid == 10 and region == "KZ" and currency == "KZT":
            return single_payload
        return multi_payload

    monkeypatch.setattr(db, "get_price_history", fake_get_history)
    monkeypatch.setattr(
        db,
        "get_product_by_external",
        lambda store_id, ext_id: {"id": 10} if (store_id, ext_id) == ("steam", "1145360") else None,
    )

    r_single = client.get("/api/products/10/price-history?region=KZ")
    assert r_single.status_code == 200
    assert r_single.json()["single_point"] is True
    assert r_single.json()["point_count"] == 1

    r_lookup = client.get(
        "/api/price-history?deal_url=https://store.steampowered.com/app/1145360/Hades/&region=US"
    )
    assert r_lookup.status_code == 200
    data = r_lookup.json()
    assert data["single_point"] is False
    assert data["point_count"] == 2
    assert data["false_discount"] is True
    assert data["false_discount_details"]["previous_regular_price_minor"] == 1999

    r_missing = client.get("/api/price-history?store_id=gog&external_id=does-not-exist&region=KZ")
    assert r_missing.status_code == 200
    assert r_missing.json() == {
        "product_id": None,
        "region": "KZ",
        "currency": "KZT",
        "points": [],
        "point_count": 0,
        "single_point": False,
        "historical_low_minor": None,
        "historical_low": None,
        "is_historical_low": False,
        "false_discount": False,
        "false_discount_details": None,
    }


def test_telegram_endpoints_csrf_webhook_and_alerts_check(monkeypatch):
    # Unauthenticated client without Origin header (simulating Telegram server / external cron)
    raw_client = TestClient(main.app, base_url="https://testserver")
    monkeypatch.setattr(db, "get_session_user", lambda tok: {"id": 9, "email": "u9@example.org", "name": "U9"} if tok == "tok9" else None)

    assert raw_client.get("/api/notifications/telegram").status_code == 401
    assert raw_client.post("/api/notifications/telegram/link").status_code == 401
    assert raw_client.post("/api/notifications/telegram/check-link").status_code == 401
    assert raw_client.delete("/api/notifications/telegram").status_code == 401
    assert raw_client.post("/api/alerts/check").status_code == 401

    # Webhook works publicly without session cookie & without Origin header
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "wh-secret-42")
    monkeypatch.setattr(
        notifications,
        "handle_telegram_webhook_update",
        lambda upd: {"ok": True, "linked": True, "username": "tg_user"},
    )
    # Missing or wrong secret -> 403
    assert raw_client.post("/api/telegram/webhook", json={"message": {"text": "/start x"}}).status_code == 403
    assert (
        raw_client.post(
            "/api/telegram/webhook",
            json={"message": {"text": "/start x"}},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        ).status_code
        == 403
    )
    # Valid secret -> 200
    wh_ok = raw_client.post(
        "/api/telegram/webhook",
        json={"message": {"text": "/start tok"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "wh-secret-42"},
    )
    assert wh_ok.status_code == 200
    assert wh_ok.json()["linked"] is True

    # Even if a stray gda_session cookie is present without Origin, webhook is not CSRF-blocked
    raw_client.cookies.set("gda_session", "tok9")
    wh_with_cookie = raw_client.post(
        "/api/telegram/webhook",
        json={"message": {"text": "/start tok"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "wh-secret-42"},
    )
    assert wh_with_cookie.status_code == 200
    raw_client.cookies.clear()

    # External cron /api/alerts/check without session cookie & without Origin
    cron_calls = []
    monkeypatch.setattr(
        notifications,
        "check_and_send_price_alerts",
        lambda user_id=None: cron_calls.append(user_id) or {"checked": 2, "sent": 1, "cancelled_stale": 0, "deduplicated": 0, "failed": 0, "skipped": 0},
    )

    monkeypatch.setenv("ALERTS_CRON_SECRET", "")
    assert raw_client.post("/api/alerts/check", headers={"X-Cron-Secret": "anything"}).status_code == 403

    monkeypatch.setenv("ALERTS_CRON_SECRET", "cron-secret-99")
    assert raw_client.post("/api/alerts/check", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    cron_ok = raw_client.post("/api/alerts/check", headers={"X-Cron-Secret": "cron-secret-99"})
    assert cron_ok.status_code == 200
    assert cron_ok.json()["sent"] == 1
    assert cron_calls == [None]

    # Signed-in browser flow with same-origin enforcement
    browser = _api_client()
    browser.cookies.set("gda_session", "tok9")

    # Cross-origin mutation still blocked by CSRF
    assert (
        browser.post("/api/alerts/check", headers={"Origin": "https://evil.example"}).status_code
        == 403
    )

    # Same-origin user alert check checks ONLY user_id=9
    user_check = browser.post("/api/alerts/check")
    assert user_check.status_code == 200
    assert cron_calls == [None, 9]

    monkeypatch.setattr(
        notifications,
        "get_telegram_status",
        lambda uid: {
            "connected": True,
            "bot_username": "DealsBot",
            "bot_configured": True,
            "connection": {"user_id": uid, "chat_id": "555", "username": "player9", "enabled": True, "connected_at": "2026-12-12T00:00:00Z"},
        },
    )
    status_resp = browser.get("/api/notifications/telegram")
    assert status_resp.status_code == 200
    assert status_resp.json()["connected"] is True
    assert status_resp.json()["username"] == "player9"

    monkeypatch.setattr(
        notifications,
        "create_telegram_link",
        lambda uid: {"token": "tok-xyz", "bot_username": "DealsBot", "deep_link": "https://t.me/DealsBot?start=tok-xyz", "expires_at": "2026-12-12T01:00:00Z"},
    )
    assert browser.post("/api/notifications/telegram/link").json()["token"] == "tok-xyz"

    monkeypatch.setattr(
        notifications,
        "check_telegram_link_via_updates",
        lambda uid: {"connected": True, "connection": {"user_id": uid, "username": "player9", "connected_at": "2026-12-12T00:05:00Z"}},
    )
    chk = browser.post("/api/notifications/telegram/check-link").json()
    assert chk["connected"] is True
    assert chk["username"] == "player9"

    monkeypatch.setattr(db, "delete_telegram_connection", lambda uid: True)
    assert browser.delete("/api/notifications/telegram").json() == {"status": "deleted"}


# ---------------------------------------------------------------------------
# PostgreSQL Integration Tests (require TEST_DATABASE_URL / isolated_database)
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("isolated_database")
def test_db_deals_history_recording_regions_and_favorites_scoping(client, monkeypatch):
    sign_in(client, "m4-regions-" + uuid4().hex)

    kz_deals = [
        {
            "title": "Hades",
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
            "sale_price_minor": 400000,
            "normal_price_minor": 400000,
            "sale_price": 4000.0,
            "normal_price": 4000.0,
            "savings": 0,
        }
    ]
    us_deals = [
        {
            "title": "Hades",
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "US",
            "currency": "USD",
            "sale_price_minor": 999,
            "normal_price_minor": 2499,
            "sale_price": 9.99,
            "normal_price": 24.99,
            "savings": 60,
        }
    ]

    def fake_fetch(region="US", currency=None, **kw):
        if region == "KZ":
            return {"deals": [dict(d) for d in kz_deals], "next_page": None, "unavailable_stores": []}
        return {"deals": [dict(d) for d in us_deals], "next_page": None, "unavailable_stores": []}

    monkeypatch.setattr(main, "fetch_catalog_deals", fake_fetch)

    # First KZ observation -> single_point=True
    r_kz1 = client.get("/api/deals?region=KZ")
    assert r_kz1.status_code == 200
    pid = r_kz1.json()["deals"][0]["product_id"]
    assert pid is not None

    hist1 = client.get(f"/api/products/{pid}/price-history?region=KZ&currency=KZT").json()
    assert hist1["point_count"] == 1
    assert hist1["single_point"] is True
    assert hist1["historical_low_minor"] == 400000

    # US observation stays strictly isolated (USD 9.99 vs KZT 4000.00)
    r_us = client.get("/api/deals?region=US")
    assert r_us.status_code == 200
    assert r_us.json()["deals"][0]["historical_low_minor"] == 999

    # Inflated base price before discount in KZ -> false_discount=True & new historical low
    kz_deals[0].update({
        "sale_price_minor": 350000,
        "normal_price_minor": 700000,
        "sale_price": 3500.0,
        "normal_price": 7000.0,
        "savings": 50,
    })
    r_kz2 = client.get("/api/deals?region=KZ")
    assert r_kz2.status_code == 200
    deal_kz2 = r_kz2.json()["deals"][0]
    assert deal_kz2["is_historical_low"] is True
    assert deal_kz2["historical_low_minor"] == 350000
    assert deal_kz2["false_discount"] is True
    assert deal_kz2["false_discount_details"]["previous_regular_price_minor"] == 400000
    assert deal_kz2["false_discount_details"]["current_regular_price_minor"] == 700000

    hist2 = client.get("/api/price-history?store_id=steam&external_id=1145360&region=KZ").json()
    assert hist2["point_count"] == 2
    assert hist2["single_point"] is False
    assert hist2["false_discount"] is True

    # Region-scoped favorites: save in KZ, verify is_favorite is False in US and True in KZ
    fav_resp = client.post(
        "/api/favorites",
        json={
            "title": "Hades",
            "store_name": "Steam",
            "store_id": "steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
            "sale_price_minor": 350000,
            "normal_price_minor": 700000,
            "target_price_minor": 300000,
        },
    )
    assert fav_resp.status_code == 200
    assert client.get("/api/deals?region=KZ").json()["deals"][0]["is_favorite"] is True
    assert client.get("/api/deals?region=US").json()["deals"][0]["is_favorite"] is False

    # Save US favorite too, then delete ONLY KZ favorite
    assert client.post(
        "/api/favorites",
        json={
            "title": "Hades",
            "store_name": "Steam",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "US",
            "currency": "USD",
            "sale_price": 9.99,
            "normal_price": 24.99,
        },
    ).status_code == 200

    del_kz = client.post(
        "/api/favorites/delete-by-url",
        json={
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
        },
    )
    assert del_kz.status_code == 200
    assert del_kz.json() == {"status": "deleted"}
    remaining = client.get("/api/favorites").json()
    assert len(remaining) == 1
    assert remaining[0]["region"] == "US"
    assert remaining[0]["currency"] == "USD"


@pytest.mark.usefixtures("isolated_database")
def test_db_favorites_missing_price_422_and_minor_units(client):
    sign_in(client, "m4-fav-" + uuid4().hex)

    assert (
        client.post(
            "/api/favorites",
            json={
                "title": "No Price",
                "store_name": "Steam",
                "deal_url": "https://store.steampowered.com/app/999999/",
            },
        ).status_code
        == 422
    )

    saved = client.post(
        "/api/favorites",
        json={
            "title": "Celeste",
            "store_name": "Steam",
            "deal_url": "https://store.steampowered.com/app/504230/",
            "region": "KZ",
            "currency": "KZT",
            "sale_price_minor": 250050,
            "target_price_minor": 180000,
        },
    )
    assert saved.status_code == 200
    fav = client.get("/api/favorites").json()[0]
    assert fav["sale_price_minor"] == 250050
    assert fav["normal_price_minor"] == 250050
    assert fav["target_price_minor"] == 180000
    assert fav["sale_price"] == 2500.5
    assert fav["target_price"] == 1800.0


@pytest.mark.usefixtures("isolated_database")
def test_db_telegram_webhook_link_alerts_stale_and_dedup(client, monkeypatch):
    sign_in(client, "m4-tg-" + uuid4().hex)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot-test-token")
    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "GameDealsTestBot")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "wh-sec-integration")
    monkeypatch.setenv("ALERTS_CRON_SECRET", "cron-sec-integration")

    sent_messages = []

    class FakeTg:
        def send_message(self, chat_id: str, text: str) -> dict:
            sent_messages.append({"chat_id": chat_id, "text": text})
            return {"message_id": len(sent_messages)}

        def get_updates(self, offset=None, timeout=0):
            return []

    fake_tg = FakeTg()
    monkeypatch.setattr(notifications, "get_telegram_client", lambda tc=None: tc or fake_tg)

    link = client.post("/api/notifications/telegram/link").json()
    assert link["deep_link"].startswith("https://t.me/GameDealsTestBot?start=")

    # Public webhook without session cookie or Origin links the account
    anon = TestClient(main.app, base_url="https://testserver")
    wh = anon.post(
        "/api/telegram/webhook",
        json={
            "message": {
                "text": f"/start {link['token']}",
                "chat": {"id": 888123},
                "from": {"id": 888123, "username": "tg_hero"},
            }
        },
        headers={"X-Telegram-Bot-Api-Secret-Token": "wh-sec-integration"},
    )
    assert wh.status_code == 200
    assert wh.json()["linked"] is True

    status = client.get("/api/notifications/telegram").json()
    assert status["connected"] is True
    assert status["username"] == "tg_hero"

    # Two favorites below target: one stays below target (sends), one becomes stale
    client.post(
        "/api/favorites",
        json={
            "title": "Alert Hit",
            "store_name": "Steam",
            "store_id": "steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
            "sale_price_minor": 200000,
            "normal_price_minor": 400000,
            "target_price_minor": 250000,
        },
    )
    client.post(
        "/api/favorites",
        json={
            "title": "Stale Hit",
            "store_name": "Steam",
            "store_id": "steam",
            "platform_game_id": "620",
            "deal_url": "https://store.steampowered.com/app/620/",
            "region": "US",
            "currency": "USD",
            "sale_price_minor": 300,
            "normal_price_minor": 999,
            "target_price_minor": 500,
        },
    )

    def fake_live_price(candidate):
        if candidate["title"] == "Alert Hit":
            return {"sale_price_minor": 195000, "regular_price_minor": 400000, "discount_percent": 51.0, "currency": "KZT"}
        return {"sale_price_minor": 999, "regular_price_minor": 999, "discount_percent": 0.0, "currency": "USD"}

    monkeypatch.setattr(notifications, "fetch_live_price_for_candidate", fake_live_price)

    sent_messages.clear()
    first = anon.post("/api/alerts/check", headers={"X-Cron-Secret": "cron-sec-integration"})
    assert first.status_code == 200
    summary1 = first.json()
    assert summary1["sent"] == 1
    assert summary1["cancelled_stale"] == 1
    assert len(sent_messages) == 1
    assert "Alert Hit" in sent_messages[0]["text"]

    # Second run deduplicates both without resending
    second = anon.post("/api/alerts/check", headers={"X-Cron-Secret": "cron-sec-integration"})
    assert second.status_code == 200
    summary2 = second.json()
    assert summary2["sent"] == 0
    assert summary2["deduplicated"] >= 1
    assert len(sent_messages) == 1

    # Unlink
    assert client.delete("/api/notifications/telegram").json() == {"status": "deleted"}
    assert client.get("/api/notifications/telegram").json()["connected"] is False
