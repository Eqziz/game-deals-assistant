"""Unit and PostgreSQL integration tests for Telegram linking & price alerts."""

import asyncio
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import db, notifications


class FakeTelegramClient:
    def __init__(self, updates=None, send_error=None, updates_error=None):
        self.updates = list(updates or [])
        self.send_error = send_error
        self.updates_error = updates_error
        self.sent_messages: list[dict] = []

    def send_message(self, chat_id: str, text: str) -> dict:
        if self.send_error is not None:
            raise self.send_error
        msg = {"chat_id": str(chat_id), "text": text}
        self.sent_messages.append(msg)
        return {"message_id": len(self.sent_messages), "chat": {"id": chat_id}}

    def get_updates(self, offset=None, timeout: int = 0) -> list[dict]:
        if self.updates_error is not None:
            raise self.updates_error
        return list(self.updates)


class _FakeHttpxResp:
    def __init__(self, status_code=200, json_data=None):
        self.status_code = status_code
        self._json = json_data

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("GET", "https://api.telegram.org")
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=req,
                response=httpx.Response(self.status_code, request=req),
            )


# ---------------------------------------------------------------------------
# Pure Unit Tests (no PostgreSQL required; selected by `-k "not db"`)
# ---------------------------------------------------------------------------


def test_bot_api_telegram_client_send_and_updates_and_409(monkeypatch):
    calls = []

    class _FakeHttpClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json=None):
            calls.append(("POST", url, json))
            return _FakeHttpxResp(200, {"ok": True, "result": {"message_id": 77}})

        def get(self, url, params=None):
            calls.append(("GET", url, params))
            if params and params.get("offset") == 999:
                return _FakeHttpxResp(409, {"ok": False, "error_code": 409})
            return _FakeHttpxResp(200, {"ok": True, "result": [{"update_id": 1}]})

    monkeypatch.setattr(httpx, "Client", _FakeHttpClient)

    with pytest.raises(notifications.TelegramConfigurationError):
        notifications.BotApiTelegramClient("")

    client = notifications.BotApiTelegramClient("test-token-123")
    sent = client.send_message("12345", "Hello!")
    assert sent == {"message_id": 77}
    assert calls[0][0] == "POST"
    assert calls[0][1].endswith("/bottest-token-123/sendMessage")
    assert calls[0][2] == {"chat_id": "12345", "text": "Hello!"}

    updates = client.get_updates(offset=10, timeout=0)
    assert updates == [{"update_id": 1}]
    assert calls[1][2] == {"timeout": 0, "offset": 10}

    with pytest.raises(notifications.TelegramWebhookConflictError):
        client.get_updates(offset=999)


def test_create_telegram_link_deep_link(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "@GameDealsBot")
    monkeypatch.setattr(db, "create_telegram_link_token", lambda uid, ttl_minutes=15: "tok_abc123")

    res = notifications.create_telegram_link(42)
    assert res["token"] == "tok_abc123"
    assert res["bot_username"] == "GameDealsBot"
    assert res["deep_link"] == "https://t.me/GameDealsBot?start=tok_abc123"
    assert res["expires_at"]

    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "")
    res_no_bot = notifications.create_telegram_link(42)
    assert res_no_bot["bot_username"] is None
    assert res_no_bot["deep_link"] is None


def test_webhook_update_parsing_and_reply(monkeypatch):
    consumed = []
    upserted = []

    def fake_consume(token, user_id=None):
        consumed.append((token, user_id))
        return 7 if token == "valid-token" else None

    def fake_upsert(user_id, chat_id, username=None, enabled=True):
        row = {"user_id": user_id, "chat_id": chat_id, "username": username, "enabled": enabled}
        upserted.append(row)
        return row

    monkeypatch.setattr(db, "consume_telegram_link_token", fake_consume)
    monkeypatch.setattr(db, "upsert_telegram_connection", fake_upsert)

    tg = FakeTelegramClient()

    # Non-/start message is ignored
    ignored = notifications.handle_telegram_webhook_update(
        {"message": {"text": "hello", "chat": {"id": 100}}},
        telegram_client=tg,
    )
    assert ignored == {"ok": True, "linked": False, "reason": "ignored"}
    assert tg.sent_messages == []

    # Invalid/expired token does not link
    bad = notifications.handle_telegram_webhook_update(
        {"message": {"text": "/start expired-token", "chat": {"id": 100}}},
        telegram_client=tg,
    )
    assert bad == {"ok": True, "linked": False, "reason": "invalid_or_expired_token"}
    assert tg.sent_messages == []

    # Valid /start@BotName <token> links and sends confirmation
    ok = notifications.handle_telegram_webhook_update(
        {
            "message": {
                "text": "/start@GameDealsBot valid-token",
                "chat": {"id": 555123},
                "from": {"id": 555123, "username": "alice"},
            }
        },
        telegram_client=tg,
    )
    assert ok["linked"] is True
    assert ok["user_id"] == 7
    assert ok["chat_id"] == "555123"
    assert upserted == [{"user_id": 7, "chat_id": "555123", "username": "alice", "enabled": True}]
    assert len(tg.sent_messages) == 1
    assert tg.sent_messages[0]["chat_id"] == "555123"


def test_check_telegram_link_via_updates_user_scoped_and_409(monkeypatch):
    # Token belongs strictly to user 1; user 2 must never consume user 1's token
    tokens = {"tok-user-1": 1}

    def fake_consume(token, user_id=None):
        owner = tokens.get(token)
        if owner is None:
            return None
        if user_id is not None and owner != user_id:
            return None
        return tokens.pop(token)

    monkeypatch.setattr(db, "consume_telegram_link_token", fake_consume)
    monkeypatch.setattr(db, "get_telegram_connection", lambda uid: None)
    monkeypatch.setattr(
        db,
        "upsert_telegram_connection",
        lambda user_id, chat_id, username=None, enabled=True: {
            "user_id": user_id,
            "chat_id": chat_id,
            "username": username,
            "enabled": enabled,
        },
    )

    updates = [
        {"update_id": 1, "message": {"text": "/start tok-user-1", "chat": {"id": 9001}, "from": {"username": "u1"}}}
    ]
    tg = FakeTelegramClient(updates=updates)

    # User 2 checks first -> must NOT match or consume User 1's token
    res_u2 = notifications.check_telegram_link_via_updates(2, telegram_client=tg)
    assert res_u2 == {"connected": False, "detail": "pending"}
    assert "tok-user-1" in tokens

    # User 1 checks -> matches and consumes User 1's token
    res_u1 = notifications.check_telegram_link_via_updates(1, telegram_client=tg)
    assert res_u1["connected"] is True
    assert res_u1["connection"]["chat_id"] == "9001"
    assert "tok-user-1" not in tokens

    # HTTP 409 webhook conflict handled gracefully without raising
    tg_409 = FakeTelegramClient(updates_error=notifications.TelegramWebhookConflictError("conflict"))
    res_409 = notifications.check_telegram_link_via_updates(2, telegram_client=tg_409)
    assert res_409 == {"connected": False, "detail": "webhook_active"}


def test_check_and_send_price_alerts_unit_flows(monkeypatch):
    candidates = [
        {
            "favorite_id": 11,
            "user_id": 1,
            "product_id": 101,
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "1145360",
            "title": "Hades",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "US",
            "currency": "USD",
            "target_price_minor": 1000,
            "chat_id": "chat-u1",
            "interval_id": 50,
            "candidate_price_minor": 799,
        },
        {
            "favorite_id": 12,
            "user_id": 1,
            "product_id": 102,
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "620",
            "title": "Portal 2",
            "deal_url": "https://store.steampowered.com/app/620/",
            "region": "KZ",
            "currency": "KZT",
            "target_price_minor": 300000,
            "chat_id": "chat-u1",
            "interval_id": 51,
            "candidate_price_minor": 200000,
        },
        {
            "favorite_id": 13,
            "user_id": 1,
            "product_id": 103,
            "store_id": "gog",
            "store_name": "GOG",
            "platform_game_id": "999",
            "title": "Stale Game",
            "deal_url": "https://www.gog.com/en/game/stale",
            "region": "US",
            "currency": "USD",
            "target_price_minor": 500,
            "chat_id": "chat-u1",
            "interval_id": 52,
            "candidate_price_minor": 400,
        },
        {
            "favorite_id": 14,
            "user_id": 1,
            "product_id": 104,
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "440",
            "title": "Mismatch Currency",
            "deal_url": "https://store.steampowered.com/app/440/",
            "region": "KZ",
            "currency": "KZT",
            "target_price_minor": 500000,
            "chat_id": "chat-u1",
            "interval_id": 53,
            "candidate_price_minor": 250000,
        },
    ]

    log_rows: dict[tuple, dict] = {}
    next_id = 1

    def fake_claim(user_id, rule_key, channel, event_key, favorite_id=None, price_minor=None, target_price_minor=None, currency=None, stale_pending_minutes=15):
        nonlocal next_id
        key = (user_id, rule_key, channel, event_key)
        if key in log_rows:
            return None
        row = {"id": next_id, "key": key, "status": "pending", "price_minor": price_minor}
        log_rows[key] = row
        next_id += 1
        return row["id"]

    def fake_update(log_id, status, price_minor=None, error_detail=None):
        for row in log_rows.values():
            if row["id"] == log_id:
                row["status"] = status
                if price_minor is not None:
                    row["price_minor"] = price_minor
                row["error_detail"] = error_detail

    def fake_record_interval(user_id, rule_key, channel, event_key, favorite_id=None, price_minor=None, target_price_minor=None, currency=None):
        nonlocal next_id
        key = (user_id, rule_key, channel, event_key)
        if key not in log_rows:
            log_rows[key] = {"id": next_id, "key": key, "status": "sent", "price_minor": price_minor}
            next_id += 1

    monkeypatch.setattr(db, "list_telegram_alert_candidates", lambda user_id=None: candidates)
    monkeypatch.setattr(db, "claim_notification_log", fake_claim)
    monkeypatch.setattr(db, "update_notification_log_status", fake_update)
    monkeypatch.setattr(db, "record_notification_sent_for_interval", fake_record_interval)

    def fake_fetcher(cand):
        fid = cand["favorite_id"]
        if fid == 11:
            return {"sale_price_minor": 799, "currency": "USD", "interval_id": 50}
        if fid == 12:
            # New interval created during live fetch
            return {"sale_price_minor": 250000, "currency": "KZT", "interval_id": 99}
        if fid == 13:
            # Price bounced back >= target_price_minor
            return {"sale_price_minor": 500, "currency": "USD"}
        if fid == 14:
            # Returned USD instead of KZT -> must cancel_stale!
            return {"sale_price_minor": 1000, "currency": "USD"}
        return None

    tg = FakeTelegramClient()
    res1 = notifications.check_and_send_price_alerts(telegram_client=tg, price_fetcher=fake_fetcher)
    assert res1 == {
        "checked": 4,
        "sent": 2,
        "cancelled_stale": 2,
        "deduplicated": 0,
        "failed": 0,
        "skipped": 0,
    }
    assert len(tg.sent_messages) == 2
    assert "$7.99" in tg.sent_messages[0]["text"]
    assert "US / USD" in tg.sent_messages[0]["text"]
    assert "2 500 ₸" in tg.sent_messages[1]["text"]
    assert "KZ / KZT" in tg.sent_messages[1]["text"]

    # Simulate candidate 12 now pointing to new interval 99 on subsequent run
    candidates[1]["interval_id"] = 99
    res2 = notifications.check_and_send_price_alerts(telegram_client=tg, price_fetcher=fake_fetcher)
    assert res2["deduplicated"] == 4
    assert res2["sent"] == 0
    assert len(tg.sent_messages) == 2


def test_check_and_send_price_alerts_handles_send_failure(monkeypatch):
    candidates = [
        {
            "favorite_id": 21,
            "user_id": 2,
            "product_id": None,
            "store_id": "epic",
            "store_name": "Epic Games Store",
            "title": "Alan Wake 2",
            "deal_url": "https://store.epicgames.com/p/alan-wake-2",
            "region": "US",
            "currency": "USD",
            "target_price_minor": 3000,
            "chat_id": "chat-u2",
            "interval_id": None,
            "candidate_price_minor": 2499,
        }
    ]
    statuses = []
    monkeypatch.setattr(db, "list_telegram_alert_candidates", lambda user_id=None: candidates)
    monkeypatch.setattr(db, "claim_notification_log", lambda *a, **kw: 101)
    monkeypatch.setattr(
        db,
        "update_notification_log_status",
        lambda log_id, status, price_minor=None, error_detail=None: statuses.append((log_id, status, error_detail)),
    )

    tg = FakeTelegramClient(send_error=RuntimeError("Telegram 502"))
    res = notifications.check_and_send_price_alerts(
        telegram_client=tg,
        price_fetcher=lambda c: {"sale_price_minor": 2499, "currency": "USD"},
    )
    assert res == {
        "checked": 1,
        "sent": 0,
        "cancelled_stale": 0,
        "deduplicated": 0,
        "failed": 1,
        "skipped": 0,
    }
    assert statuses[0][0] == 101
    assert statuses[0][1] == "failed"
    assert "RuntimeError" in statuses[0][2]


def test_fetch_live_price_for_candidate_steam_and_catalog(monkeypatch):
    from app.sources import catalog as catalog_source, steam as steam_source

    recorded = []
    monkeypatch.setattr(
        db,
        "record_price_observation",
        lambda **kw: recorded.append(kw) or {"action": "updated", "interval_id": 88},
    )

    monkeypatch.setattr(
        steam_source,
        "fetch_steam_app_price",
        lambda appid, region="US": {
            "sale_price_minor": 250000,
            "regular_price_minor": 500000,
            "discount_percent": 50.0,
            "currency": "KZT",
        }
        if appid == "1145360" and region == "KZ"
        else None,
        raising=False,
    )

    steam_res = notifications.fetch_live_price_for_candidate(
        {
            "product_id": 10,
            "store_id": "steam",
            "store_name": "Steam",
            "platform_game_id": "1145360",
            "deal_url": "https://store.steampowered.com/app/1145360/",
            "region": "KZ",
            "currency": "KZT",
        }
    )
    assert steam_res["sale_price_minor"] == 250000
    assert steam_res["currency"] == "KZT"
    assert steam_res["interval_id"] == 88
    assert len(recorded) == 1
    assert recorded[0]["region"] == "KZ"
    assert recorded[0]["currency"] == "KZT"

    # Non-Steam fallback uses catalog.fetch_catalog_deals
    monkeypatch.setattr(
        catalog_source,
        "fetch_catalog_deals",
        lambda **kw: {
            "deals": [
                {
                    "title": "Witcher 3",
                    "store_id": "gog",
                    "store_name": "GOG",
                    "deal_url": "https://www.gog.com/en/game/the_witcher_3",
                    "sale_price_minor": 999,
                    "normal_price_minor": 3999,
                    "savings": 75.0,
                    "currency": "USD",
                }
            ],
            "next_page": None,
            "unavailable_stores": [],
        },
    )
    gog_res = notifications.fetch_live_price_for_candidate(
        {
            "product_id": 11,
            "store_id": "gog",
            "store_name": "GOG",
            "title": "Witcher 3",
            "deal_url": "https://www.gog.com/en/game/the_witcher_3/",
            "region": "US",
            "currency": "USD",
        }
    )
    assert gog_res["sale_price_minor"] == 999
    assert gog_res["currency"] == "USD"
    assert gog_res["interval_id"] == 88


def test_periodic_alerts_worker_disabled_and_sleeps_before_first_poll(monkeypatch):
    called = []
    monkeypatch.setattr(notifications, "check_and_send_price_alerts", lambda: called.append(True))

    async def _run_disabled():
        stop = asyncio.Event()
        monkeypatch.setenv("PRICE_ALERT_INTERVAL_SECONDS", "0")
        await notifications.periodic_alerts_worker(stop)

    asyncio.run(_run_disabled())
    assert called == []

    async def _run_stops_before_first_poll():
        stop = asyncio.Event()
        monkeypatch.setenv("PRICE_ALERT_INTERVAL_SECONDS", "60")
        monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "bot-tok")
        task = asyncio.create_task(notifications.periodic_alerts_worker(stop))
        await asyncio.sleep(0.05)
        stop.set()
        await asyncio.wait_for(task, timeout=1.0)

    asyncio.run(_run_stops_before_first_poll())
    assert called == []


# ---------------------------------------------------------------------------
# PostgreSQL Integration Tests (require TEST_DATABASE_URL / isolated_database)
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("isolated_database")
def test_db_telegram_linking_webhook_and_user_scoped_check_link():
    user_a = db.get_or_create_google_user("tg-sub-a", "tga@example.org", "Alice")
    user_b = db.get_or_create_google_user("tg-sub-b", "tgb@example.org", "Bob")

    link_a = notifications.create_telegram_link(user_a["id"])
    link_b = notifications.create_telegram_link(user_b["id"])
    assert link_a["token"] != link_b["token"]

    tg = FakeTelegramClient(
        updates=[
            {
                "update_id": 100,
                "message": {
                    "text": f"/start {link_a['token']}",
                    "chat": {"id": 777001},
                    "from": {"id": 777001, "username": "alice_tg"},
                },
            }
        ]
    )

    # User B polling getUpdates must NEVER consume User A's token
    res_b = notifications.check_telegram_link_via_updates(user_b["id"], telegram_client=tg)
    assert res_b == {"connected": False, "detail": "pending"}
    assert db.get_telegram_connection(user_b["id"]) is None

    # User A polling getUpdates links User A cleanly
    res_a = notifications.check_telegram_link_via_updates(user_a["id"], telegram_client=tg)
    assert res_a["connected"] is True
    assert res_a["connection"]["chat_id"] == "777001"
    assert db.get_telegram_connection(user_a["id"])["username"] == "alice_tg"

    # Webhook links User B using link_b token
    wh_res = notifications.handle_telegram_webhook_update(
        {
            "message": {
                "text": f"/start@GameDealsBot {link_b['token']}",
                "chat": {"id": 777002},
                "from": {"id": 777002, "username": "bob_tg"},
            }
        },
        telegram_client=tg,
    )
    assert wh_res["linked"] is True
    assert db.get_telegram_connection(user_b["id"])["chat_id"] == "777002"

    # 409 webhook conflict during check-link does not crash
    res_conflict = notifications.check_telegram_link_via_updates(
        user_a["id"],
        telegram_client=FakeTelegramClient(
            updates_error=notifications.TelegramWebhookConflictError("webhook active")
        ),
    )
    assert res_conflict["connected"] is True


@pytest.mark.usefixtures("isolated_database")
def test_db_price_alerts_usd_kzt_dedup_and_stale_cancellation():
    user = db.get_or_create_google_user("tg-alert-u1", "alert1@example.org", "Alert User")
    db.upsert_telegram_connection(user["id"], chat_id="888001", username="alert_user", enabled=True)

    # Favorite 1: US / USD, target $10.00 (1000 cents)
    fav_usd = db.add_favorite(
        user_id=user["id"],
        title="Hades",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/1145360/",
        sale_price_minor=799,
        normal_price_minor=2499,
        savings=68.0,
        target_price_minor=1000,
        region="US",
        currency="USD",
        store_id="steam",
        platform_game_id="1145360",
    )
    t0 = datetime.now(timezone.utc) - timedelta(hours=2)
    obs_usd = db.record_price_observation(
        product_id=fav_usd["product_id"],
        region="US",
        currency="USD",
        final_price_minor=799,
        regular_price_minor=2499,
        discount_percent=68.0,
        observed_at=t0,
    )

    # Favorite 2: KZ / KZT, target 3000.00 KZT (300000 tiyns)
    fav_kzt = db.add_favorite(
        user_id=user["id"],
        title="Portal 2",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/620/",
        sale_price_minor=250000,
        normal_price_minor=500000,
        savings=50.0,
        target_price_minor=300000,
        region="KZ",
        currency="KZT",
        store_id="steam",
        platform_game_id="620",
    )
    db.record_price_observation(
        product_id=fav_kzt["product_id"],
        region="KZ",
        currency="KZT",
        final_price_minor=250000,
        regular_price_minor=500000,
        discount_percent=50.0,
        observed_at=t0,
    )

    # Favorite 3: US / USD, stale candidate (live price jumped to 1500 >= target 1000)
    fav_stale = db.add_favorite(
        user_id=user["id"],
        title="Celeste",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/504230/",
        sale_price_minor=499,
        normal_price_minor=1999,
        savings=75.0,
        target_price_minor=1000,
        region="US",
        currency="USD",
        store_id="steam",
        platform_game_id="504230",
    )
    db.record_price_observation(
        product_id=fav_stale["product_id"],
        region="US",
        currency="USD",
        final_price_minor=499,
        regular_price_minor=1999,
        discount_percent=75.0,
        observed_at=t0,
    )

    def live_fetcher(cand):
        pid = cand["product_id"]
        if pid == fav_usd["product_id"]:
            # Price dropped even lower (699) -> records a NEW interval_id in price_history!
            new_obs = db.record_price_observation(
                product_id=pid,
                region="US",
                currency="USD",
                final_price_minor=699,
                regular_price_minor=2499,
                discount_percent=72.0,
                observed_at=t0 + timedelta(minutes=30),
            )
            assert new_obs["interval_id"] != obs_usd["interval_id"]
            return {"sale_price_minor": 699, "currency": "USD", "interval_id": new_obs["interval_id"]}
        if pid == fav_kzt["product_id"]:
            return {"sale_price_minor": 250000, "currency": "KZT"}
        if pid == fav_stale["product_id"]:
            return {"sale_price_minor": 1500, "currency": "USD"}
        return None

    tg = FakeTelegramClient()
    first = notifications.check_and_send_price_alerts(
        user_id=user["id"],
        telegram_client=tg,
        price_fetcher=live_fetcher,
    )
    assert first == {
        "checked": 3,
        "sent": 2,
        "cancelled_stale": 1,
        "deduplicated": 0,
        "failed": 0,
        "skipped": 0,
    }
    assert len(tg.sent_messages) == 2
    texts = [m["text"] for m in tg.sent_messages]
    assert any("Hades" in t and "$6.99" in t and "USD" in t for t in texts)
    assert any("Portal 2" in t and "2 500 ₸" in t and "KZT" in t for t in texts)
    assert not any("Celeste" in t for t in texts)

    # Verify notification_log persisted both 'sent' (including new interval) and 'cancelled_stale'
    with db.get_connection() as conn:
        logs = conn.execute(
            "SELECT rule_key, event_key, status, price_minor, currency FROM notification_log WHERE user_id = %s ORDER BY id",
            (user["id"],),
        ).fetchall()
    assert any(r["rule_key"] == f"target_price:{fav_stale['id']}" and r["status"] == "cancelled_stale" for r in logs)
    assert any(r["rule_key"] == f"target_price:{fav_usd['id']}" and r["status"] == "sent" for r in logs)

    # Second run MUST send zero duplicates (even though fav_usd's active interval_id changed!)
    second = notifications.check_and_send_price_alerts(
        user_id=user["id"],
        telegram_client=tg,
        price_fetcher=live_fetcher,
    )
    assert second == {
        "checked": 3,
        "sent": 0,
        "cancelled_stale": 0,
        "deduplicated": 3,
        "failed": 0,
        "skipped": 0,
    }
    assert len(tg.sent_messages) == 2


@pytest.mark.usefixtures("isolated_database")
def test_db_cross_currency_isolation_kz_favorite_not_triggered_by_us_price():
    user = db.get_or_create_google_user("tg-curr-u1", "curr@example.org", "Currency User")
    db.upsert_telegram_connection(user["id"], chat_id="888002", username="curr_user", enabled=True)

    # KZ/KZT favorite at 5000.00 KZT (500000 tiyns) with target 3000.00 KZT (300000 tiyns) -> NOT below target
    fav_kz = db.add_favorite(
        user_id=user["id"],
        title="Cross Currency Game",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/999001/",
        sale_price_minor=500000,
        normal_price_minor=500000,
        savings=0.0,
        target_price_minor=300000,
        region="KZ",
        currency="KZT",
        store_id="steam",
        platform_game_id="999001",
    )
    # Record a US/USD price of $9.99 (999 cents) for the SAME product_id!
    # 999 < 300000 numerically, so if currency/region weren't isolated it would falsely trigger.
    db.record_price_observation(
        product_id=fav_kz["product_id"],
        region="US",
        currency="USD",
        final_price_minor=999,
        regular_price_minor=1999,
        discount_percent=50.0,
    )

    tg = FakeTelegramClient()
    res = notifications.check_and_send_price_alerts(
        user_id=user["id"],
        telegram_client=tg,
        price_fetcher=lambda c: {"sale_price_minor": 999, "currency": "USD"},
    )
    assert res == {
        "checked": 0,
        "sent": 0,
        "cancelled_stale": 0,
        "deduplicated": 0,
        "failed": 0,
        "skipped": 0,
    }
    assert tg.sent_messages == []
