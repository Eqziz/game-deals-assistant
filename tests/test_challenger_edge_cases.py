"""Adversarial & boundary regression tests authored by Gate 2 Challenger."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import os

from fastapi.testclient import TestClient
import pytest

from app import db, main, money, notifications
from app.sources import catalog, epic, steam, stores


def test_money_edge_strings_and_non_finite_values():
    assert money.parse_store_price_minor("0 ₸", currency="KZT") == 0
    assert money.parse_store_price_minor("Бесплатно", currency="KZT") == 0
    assert money.parse_store_price_minor("Free to Play", currency="USD") == 0
    assert money.parse_store_price_minor("12\u202f499,50 ₸", currency="KZT") == 1249950
    assert money.parse_store_price_minor("$1,299.99", currency="USD") == 129999
    assert money.parse_store_price_minor("1 299,00 KZT", currency="KZT") == 129900

    for missing in ("", "N/A", "--", "Coming Soon", "-5.00", float("nan"), float("inf")):
        assert money.parse_store_price_minor(missing, currency="USD") is None
        assert money.parse_store_price_minor(missing, currency="KZT") is None

    assert money.to_minor_units(Decimal("19.995")) == 2000
    for bad in (float("nan"), float("inf"), float("-inf"), "-5.00", -1, True):
        with pytest.raises(ValueError):
            money.to_minor_units(bad)


def test_parse_store_price_minor_rejects_conflicting_currency_markers():
    """R1 (no cross-currency mixing): $ parsed as KZT and ₸ parsed as USD must return None."""
    assert money.parse_store_price_minor("$10", currency="KZT") is None
    assert money.parse_store_price_minor("USD 10.00", currency="KZT") is None
    assert money.parse_store_price_minor("5000 ₸", currency="USD") is None
    assert money.parse_store_price_minor("5000 KZT", currency="USD") is None
    assert stores._to_minor("5000 ₸", currency="USD") is None


def test_epic_decimals_and_catalog_region_free_only_boundaries():
    elems = [
        {
            "id": "e1",
            "title": "Dec0",
            "productSlug": "dec0",
            "price": {
                "totalPrice": {
                    "discountPrice": 2500,
                    "originalPrice": 5000,
                    "currencyCode": "KZT",
                    "currencyInfo": {"decimals": 0},
                }
            },
        },
        {
            "id": "e2",
            "title": "Dec2",
            "productSlug": "dec2",
            "price": {
                "totalPrice": {
                    "discountPrice": 250000,
                    "originalPrice": 500000,
                    "currencyCode": "KZT",
                    "currencyInfo": {"decimals": 2},
                }
            },
        },
        {
            "id": "e3",
            "title": "NullDisc",
            "productSlug": "nulldisc",
            "price": {
                "totalPrice": {
                    "discountPrice": None,
                    "originalPrice": 5000,
                    "currencyCode": "KZT",
                    "currencyInfo": {"decimals": 0},
                }
            },
        },
        {
            "id": "e4",
            "title": "WrongCurr",
            "productSlug": "wrongcurr",
            "price": {
                "totalPrice": {
                    "discountPrice": 999,
                    "originalPrice": 1999,
                    "currencyCode": "USD",
                    "currencyInfo": {"decimals": 2},
                }
            },
        },
    ]
    parsed = epic._parse_elements(elems, 0, 100, None, None, False, region="KZ", expected_currency="KZT")
    assert [(d["title"], d["sale_price_minor"]) for d in parsed] == [("Dec0", 250000), ("Dec2", 250000)]
    assert epic._parse_elements(elems, 0, 100, None, None, True, region="KZ", expected_currency="KZT") == []

    for us_store in catalog.US_ONLY_STORES:
        assert catalog.fetch_catalog_deals(store_id=us_store, region="KZ") == {
            "deals": [],
            "next_page": None,
            "unavailable_stores": [],
        }
        assert catalog.fetch_catalog_deals(store_id=us_store, region="US", currency="KZT") == {
            "deals": [],
            "next_page": None,
            "unavailable_stores": [],
        }

    finalized_free = catalog._finalize_deals(
        [
            {
                "title": "Null",
                "store_id": "steam",
                "region": "KZ",
                "currency": "KZT",
                "sale_price_minor": None,
                "sale_price": None,
            },
            {
                "title": "Zero",
                "store_id": "steam",
                "region": "KZ",
                "currency": "KZT",
                "sale_price_minor": 0,
                "normal_price_minor": 1000,
            },
        ],
        default_region="KZ",
        target_currency="KZT",
        free_only=True,
    )
    assert [d["title"] for d in finalized_free] == ["Zero"]


def test_false_discount_boundaries_and_steam_external_id():
    t = datetime(2026, 12, 12, 0, 0, tzinfo=timezone.utc)

    def iv(days_from, days_to, reg, final, disc):
        return {
            "valid_from": t - timedelta(days=days_from),
            "valid_to": (t - timedelta(days=days_to)) if days_to is not None else None,
            "regular_price_minor": reg,
            "final_price_minor": final,
            "discount_percent": disc,
        }

    # Equal / decreased -> False
    assert db.evaluate_false_discount([iv(20, 1, 2000, 2000, 0), iv(1, None, 2000, 1000, 50)])[0] is False
    assert db.evaluate_false_discount([iv(20, 10, 3000, 3000, 0), iv(10, 1, 2000, 2000, 0), iv(1, None, 2000, 1000, 50)])[0] is False
    # 2-step / simultaneous / straddling -> True
    assert db.evaluate_false_discount([iv(20, 5, 2000, 2000, 0), iv(5, 1, 3000, 3000, 0), iv(1, None, 3000, 2000, 33)])[0] is True
    assert db.evaluate_false_discount([iv(20, 1, 2000, 2000, 0), iv(1, None, 3000, 2000, 33)])[0] is True
    assert db.evaluate_false_discount([iv(120, 5, 2000, 2000, 0), iv(5, None, 3000, 2000, 33)])[0] is True
    # Higher -> lower -> back to middle -> True (raised from 2000 to 2500)
    up_after_drop = db.evaluate_false_discount(
        [iv(20, 10, 3000, 3000, 0), iv(10, 1, 2000, 2000, 0), iv(1, None, 2500, 1500, 40)]
    )
    assert up_after_drop[0] is True
    assert up_after_drop[1]["previous_regular_price_minor"] == 2000
    # Pure decrease from 3000 to 2500 -> False
    assert db.evaluate_false_discount([iv(20, 1, 3000, 3000, 0), iv(1, None, 2500, 1500, 40)])[0] is False
    # Zero discount / final >= regular -> False
    assert db.evaluate_false_discount([iv(20, 1, 2000, 2000, 0), iv(1, None, 3000, 3000, 0)])[0] is False
    assert db.evaluate_false_discount([iv(20, 1, 2000, 2000, 0), iv(1, None, 3000, 3000, 10)])[0] is False

    # Steam slugged vs unslugged URLs resolve identically
    assert money.extract_external_id("steam", None, None, "https://store.steampowered.com/app/1145360/Hades/") == "1145360"
    assert money.extract_external_id("steam", None, None, "https://store.steampowered.com/app/1145360/") == "1145360"


def test_api_minimal_deal_favorites_validation_and_public_webhook_cron(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(
        main,
        "fetch_catalog_deals",
        lambda **kw: {
            "deals": [
                {
                    "title": "Minimal Null",
                    "store_name": "Steam",
                    "deal_url": "https://store.steampowered.com/app/1145360/",
                    "sale_price": None,
                }
            ],
            "next_page": None,
            "unavailable_stores": [],
        },
    )

    browser = TestClient(main.app, base_url="https://testserver", headers={"Origin": "https://testserver"})
    r_deals = browser.get("/api/deals")
    assert r_deals.status_code == 200
    deal = r_deals.json()["deals"][0]
    assert deal["sale_price"] is None
    assert deal["sale_price_minor"] is None
    assert deal["store_id"] == "steam"
    assert deal["region"] == "US"
    assert deal["currency"] == "USD"

    monkeypatch.setattr(db, "get_session_user", lambda tok: {"id": 1, "email": "u@e.org", "name": "U"} if tok == "tok" else None)
    browser.cookies.set("gda_session", "tok")

    assert (
        browser.post(
            "/api/favorites",
            json={
                "title": "No Price",
                "store_name": "Steam",
                "deal_url": "https://store.steampowered.com/app/1/",
                "sale_price": None,
                "sale_price_minor": None,
            },
        ).status_code
        == 422
    )
    assert (
        browser.post(
            "/api/favorites",
            json={
                "title": "Neg Target",
                "store_name": "Steam",
                "deal_url": "https://store.steampowered.com/app/1/",
                "sale_price": 5.0,
                "target_price": -1.0,
            },
        ).status_code
        == 422
    )

    # Public webhook & cron without session cookie
    anon = TestClient(main.app, base_url="https://testserver")
    monkeypatch.setattr(notifications, "handle_telegram_webhook_update", lambda upd: {"ok": True, "linked": False, "reason": "ignored"})
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "wh-secret")
    assert anon.post("/api/telegram/webhook", json={"message": {"text": "hi"}}).status_code == 403
    assert (
        anon.post(
            "/api/telegram/webhook",
            json={"message": {"text": "hi"}},
            headers={"X-Telegram-Bot-Api-Secret-Token": "wh-secret"},
        ).status_code
        == 200
    )
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    assert anon.post("/api/telegram/webhook", json={"message": {"text": "hi"}}).status_code == 200

    monkeypatch.setattr(
        notifications,
        "check_and_send_price_alerts",
        lambda user_id=None: {"checked": 1, "sent": 0, "cancelled_stale": 0, "deduplicated": 0, "failed": 0, "skipped": 0},
    )
    monkeypatch.setenv("ALERTS_CRON_SECRET", "cron-secret")
    assert anon.post("/api/alerts/check", headers={"X-Cron-Secret": "cron-secret"}).status_code == 200


def test_alerts_new_interval_id_dedup_on_second_run(monkeypatch):
    candidates = [
        {
            "favorite_id": 1,
            "user_id": 10,
            "product_id": 100,
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "1145360",
            "title": "Hades",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "US",
            "currency": "USD",
            "target_price_minor": 1000,
            "chat_id": "chat-10",
            "interval_id": 50,
            "candidate_price_minor": 799,
        }
    ]
    logs = {}
    seq = 1

    def fake_claim(user_id, rule_key, channel, event_key, **kw):
        nonlocal seq
        k = (user_id, rule_key, channel, event_key)
        if k in logs:
            return None
        logs[k] = {"id": seq, "status": "pending"}
        seq += 1
        return logs[k]["id"]

    def fake_update(log_id, status, price_minor=None, error_detail=None):
        for row in logs.values():
            if row["id"] == log_id:
                row["status"] = status

    def fake_record_new_interval(user_id, rule_key, channel, event_key, **kw):
        nonlocal seq
        k = (user_id, rule_key, channel, event_key)
        if k not in logs:
            logs[k] = {"id": seq, "status": "sent"}
            seq += 1

    monkeypatch.setattr(db, "list_telegram_alert_candidates", lambda user_id=None: candidates)
    monkeypatch.setattr(db, "claim_notification_log", fake_claim)
    monkeypatch.setattr(db, "update_notification_log_status", fake_update)
    monkeypatch.setattr(db, "record_notification_sent_for_interval", fake_record_new_interval)

    sent = []

    class FakeTg:
        def send_message(self, chat_id, text):
            sent.append((chat_id, text))
            return {"message_id": len(sent)}

        def get_updates(self, offset=None, timeout=0):
            return []

    res1 = notifications.check_and_send_price_alerts(
        telegram_client=FakeTg(),
        price_fetcher=lambda c: {"sale_price_minor": 699, "currency": "USD", "interval_id": 51},
    )
    assert res1["sent"] == 1
    assert len(sent) == 1

    # Next run sees the newly opened interval_id=51
    candidates[0]["interval_id"] = 51
    res2 = notifications.check_and_send_price_alerts(
        telegram_client=FakeTg(),
        price_fetcher=lambda c: {"sale_price_minor": 699, "currency": "USD", "interval_id": 51},
    )
    assert res2["sent"] == 0
    assert res2["deduplicated"] == 1
    assert len(sent) == 1


def test_render_dockerfile_and_requirements_stack_constraints():
    root = Path(__file__).resolve().parent.parent
    for fname in ("render.yaml", "Dockerfile", "requirements.txt"):
        content = (root / fname).read_text(encoding="utf-8").lower()
        for forbidden in ("golang", "next.js", "nextjs", "nats", "meilisearch", "valkey", "redis"):
            assert forbidden not in content
