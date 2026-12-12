from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest

from app import db, money


# ---------------------------------------------------------------------------
# Pure Unit Tests (no database required)
# ---------------------------------------------------------------------------


def test_money_region_currency_normalization():
    assert money.REGION_CURRENCY_MAP == {"US": "USD", "KZ": "KZT"}
    assert money.normalize_region(None) == "US"
    assert money.normalize_region("  ") == "US"
    assert money.normalize_region("kz") == "KZ"
    assert money.normalize_region("US") == "US"
    with pytest.raises(ValueError):
        money.normalize_region("EU")

    assert money.normalize_currency(None, "US") == "USD"
    assert money.normalize_currency(None, "kz") == "KZT"
    assert money.normalize_currency("kzt") == "KZT"
    assert money.normalize_currency("usd", "US") == "USD"
    with pytest.raises(ValueError):
        money.normalize_currency("EUR")


def test_money_minor_unit_conversions():
    assert money.to_minor_units(None) is None
    assert money.to_minor_units(0) == 0
    assert money.to_minor_units("0.00") == 0
    assert money.to_minor_units(4.99) == 499
    assert money.to_minor_units("19.995") == 2000  # ROUND_HALF_UP
    assert money.to_minor_units("2600.50") == 260050
    assert money.to_minor_units(1299) == 129900

    for bad in (-1, -0.01, "-5.00", float("nan"), float("inf"), True, "abc"):
        with pytest.raises(ValueError):
            money.to_minor_units(bad)

    assert money.minor_to_major(None) is None
    assert money.minor_to_major(0) == 0.0
    assert money.minor_to_major(499) == 4.99
    assert money.minor_to_major(250000) == 2500.0


def test_parse_store_price_minor_usd_and_kzt():
    # USD formats
    assert money.parse_store_price_minor("$4.99", "USD") == 499
    assert money.parse_store_price_minor("$1,299.99", "USD") == 129999
    assert money.parse_store_price_minor("USD 19.99", "USD") == 1999
    assert money.parse_store_price_minor("19.99 USD", "USD") == 1999
    assert money.parse_store_price_minor("$0", "USD") == 0
    assert money.parse_store_price_minor("$0.00", "USD") == 0

    # KZT formats (spaces, NBSP, narrow NBSP, comma decimal, symbols)
    assert money.parse_store_price_minor("5 200₸", "KZT") == 520000
    assert money.parse_store_price_minor("5\xa0200\u202f₸", "KZT") == 520000
    assert money.parse_store_price_minor("12\xa0499,50 ₸", "KZT") == 1249950
    assert money.parse_store_price_minor("1200 KZT", "KZT") == 120000
    assert money.parse_store_price_minor("2 500 тг", "KZT") == 250000
    assert money.parse_store_price_minor("0₸", "KZT") == 0

    # Separator disambiguation
    assert money.parse_store_price_minor("1.299,99", "USD") == 129999
    assert money.parse_store_price_minor("2600,50", "KZT") == 260050
    assert money.parse_store_price_minor("1,299", "USD") == 129900

    # Explicit free labels -> 0
    for label in ("Free", "Free to Play", "Free-to-Play", "Бесплатно", "бесплатно"):
        assert money.parse_store_price_minor(label, "USD") == 0
        assert money.parse_store_price_minor(label, "KZT") == 0

    # Missing / unparseable / negative -> None (NEVER 0)
    for missing in (None, "", "   ", "N/A", "--", "TBD", "Coming Soon", "Unavailable", "-$5.00", "1.299.00", "abc"):
        assert money.parse_store_price_minor(missing, "USD") is None
        assert money.parse_store_price_minor(missing, "KZT") is None

    # Conflicting / foreign currency markers -> None (no cross-currency mixing)
    for usd_only in ("$10", "US$10.00", "USD 10.00", "$0"):
        assert money.parse_store_price_minor(usd_only, "KZT") is None
    for kzt_only in ("5000 ₸", "5000KZT", "5000 KZT", "5000 тг", "0₸"):
        assert money.parse_store_price_minor(kzt_only, "USD") is None
    for foreign in ("€10.00", "10 EUR", "£9.99", "500 ₽", "500 RUB"):
        assert money.parse_store_price_minor(foreign, "USD") is None
        assert money.parse_store_price_minor(foreign, "KZT") is None


def test_extract_external_id_and_derive_store_id():
    id1 = money.extract_external_id("steam", None, None, "https://store.steampowered.com/app/1145360/")
    id2 = money.extract_external_id("steam", None, None, "https://store.steampowered.com/app/1145360/Hades/?snr=1_7_7")
    assert id1 == "1145360"
    assert id2 == "1145360"

    assert money.extract_external_id("gog", "1207658924", None, "https://www.gog.com/en/game/witcher") == "1207658924"
    assert money.extract_external_id("epic", None, None, "https://store.epicgames.com/en-US/p/hades/?lang=en") == "https://store.epicgames.com/en-US/p/hades"

    assert money.derive_store_id(None, "Steam") == "steam"
    assert money.derive_store_id(None, "Epic Games Store") == "epic"
    assert money.derive_store_id(None, "Battle.net") == "battlenet"
    assert money.derive_store_id(None, "EA") == "ea"
    assert money.derive_store_id("GOG", "GOG.com") == "gog"


def test_false_discount_pure_logic():
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)

    # Empty -> False
    assert db.evaluate_false_discount([]) == (False, None)

    # Unchanged regular price -> False
    unchanged = [
        {
            "valid_from": now - timedelta(days=20),
            "valid_to": now - timedelta(days=2),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=2),
            "valid_to": None,
            "regular_price_minor": 2000,
            "final_price_minor": 1000,
            "discount_percent": 50,
        },
    ]
    assert db.evaluate_false_discount(unchanged) == (False, None)

    # Decreased regular price -> False
    decreased = [
        {
            "valid_from": now - timedelta(days=30),
            "valid_to": now - timedelta(days=10),
            "regular_price_minor": 2500,
            "final_price_minor": 2500,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=10),
            "valid_to": now - timedelta(days=1),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=1),
            "valid_to": None,
            "regular_price_minor": 2000,
            "final_price_minor": 1000,
            "discount_percent": 50,
        },
    ]
    assert db.evaluate_false_discount(decreased) == (False, None)

    # 2-step increase before sale -> True
    two_step = [
        {
            "valid_from": now - timedelta(days=30),
            "valid_to": now - timedelta(days=5),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=5),
            "valid_to": now - timedelta(days=1),
            "regular_price_minor": 3000,
            "final_price_minor": 3000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=1),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 2010,
            "discount_percent": 33,
        },
    ]
    flagged, details = db.evaluate_false_discount(two_step)
    assert flagged is True
    assert details["previous_regular_price_minor"] == 2000
    assert details["current_regular_price_minor"] == 3000

    # Simultaneous increase with sale -> True
    simultaneous = [
        {
            "valid_from": now - timedelta(days=20),
            "valid_to": now - timedelta(days=1),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=1),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 2010,
            "discount_percent": 33,
        },
    ]
    flagged_sim, details_sim = db.evaluate_false_discount(simultaneous)
    assert flagged_sim is True
    assert details_sim["previous_regular_price_minor"] == 2000

    # Straddling interval started >90 days ago, still active into lookback window -> True
    straddling = [
        {
            "valid_from": now - timedelta(days=120),
            "valid_to": now - timedelta(days=5),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=5),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 2010,
            "discount_percent": 33,
        },
    ]
    assert db.evaluate_false_discount(straddling)[0] is True

    # Ended before 90-day lookback window -> False
    stale_only = [
        {
            "valid_from": now - timedelta(days=150),
            "valid_to": now - timedelta(days=95),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=95),
            "valid_to": now - timedelta(days=5),
            "regular_price_minor": 3000,
            "final_price_minor": 3000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=5),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 2010,
            "discount_percent": 33,
        },
    ]
    assert db.evaluate_false_discount(stale_only) == (False, None)

    # Returned to normal (0% discount) -> False
    returned_normal = two_step[:-1] + [
        {
            "valid_from": now - timedelta(days=1),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 3000,
            "discount_percent": 0,
        }
    ]
    assert db.evaluate_false_discount(returned_normal) == (False, None)

    # Dropped from higher regular price -> False
    dropped_after_peak = [
        {
            "valid_from": now - timedelta(days=40),
            "valid_to": now - timedelta(days=20),
            "regular_price_minor": 2000,
            "final_price_minor": 2000,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=20),
            "valid_to": now - timedelta(days=5),
            "regular_price_minor": 3500,
            "final_price_minor": 3500,
            "discount_percent": 0,
        },
        {
            "valid_from": now - timedelta(days=5),
            "valid_to": None,
            "regular_price_minor": 3000,
            "final_price_minor": 2010,
            "discount_percent": 33,
        },
    ]
    assert db.evaluate_false_discount(dropped_after_peak) == (False, None)


# ---------------------------------------------------------------------------
# PostgreSQL Integration Tests
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("isolated_database")
def test_db_clean_migrations_001_to_005():
    db.check_db()
    with db.get_connection() as conn:
        versions = {
            r["version"]
            for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        assert {
            "001_initial",
            "002_verified_game_accounts",
            "003_multiplatform_library_sync",
            "004_regions_bigint_price_history",
            "005_telegram_notifications",
        }.issubset(versions)

        fav_cols = {
            r["column_name"]: r["data_type"]
            for r in conn.execute(
                """SELECT column_name, data_type
                   FROM information_schema.columns
                   WHERE table_schema = current_schema() AND table_name = 'favorites'"""
            ).fetchall()
        }
        assert fav_cols["sale_price_minor"] == "bigint"
        assert fav_cols["normal_price_minor"] == "bigint"
        assert fav_cols["target_price_minor"] == "bigint"
        assert "sale_price" not in fav_cols
        assert "normal_price" not in fav_cols
        assert "target_price" not in fav_cols


@pytest.mark.usefixtures("isolated_database")
def test_db_migration_004_upgrade_from_003_backfills_favorites(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    upgrade_schema = "qa_upgrade_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(upgrade_schema)))
        try:
            monkeypatch.setenv("PGOPTIONS", "-c search_path=" + upgrade_schema)
            with db.get_connection() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS schema_migrations (
                        version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
                    )"""
                )
                for mig in (
                    "001_initial",
                    "002_verified_game_accounts",
                    "003_multiplatform_library_sync",
                ):
                    sql_text = (db.MIGRATIONS / f"{mig}.sql").read_text(encoding="utf-8")
                    conn.execute(sql_text)
                    conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (mig,))

                user = conn.execute(
                    """INSERT INTO users (google_subject, email, name)
                       VALUES (%s, %s, %s) RETURNING id""",
                    ("legacy-sub", "legacy@example.org", "Legacy User"),
                ).fetchone()
                conn.execute(
                    """INSERT INTO favorites
                       (user_id, title, store_name, deal_url, sale_price, normal_price, savings, target_price)
                       VALUES
                       (%s, 'Hades', 'Steam', 'https://store.steampowered.com/app/1145360/', 4.99, 24.99, 80, 4.99),
                       (%s, 'Witcher 3', 'GOG', 'https://www.gog.com/en/game/the_witcher_3', 9.99, 39.99, 75, NULL)""",
                    (user["id"], user["id"]),
                )

            db.init_db()
            db.check_db()

            favs = db.list_favorites(user["id"])
            assert len(favs) == 2
            by_title = {f["title"]: f for f in favs}
            assert by_title["Hades"]["sale_price_minor"] == 499
            assert by_title["Hades"]["normal_price_minor"] == 2499
            assert by_title["Hades"]["target_price_minor"] == 499
            assert by_title["Hades"]["store_id"] == "steam"
            assert by_title["Hades"]["platform_game_id"] == "1145360"
            assert by_title["Hades"]["product_id"] is not None
            assert by_title["Hades"]["region"] == "US"
            assert by_title["Hades"]["currency"] == "USD"

            assert by_title["Witcher 3"]["sale_price_minor"] == 999
            assert by_title["Witcher 3"]["target_price_minor"] is None
            assert by_title["Witcher 3"]["store_id"] == "gog"
            assert by_title["Witcher 3"]["product_id"] is not None

            # Verify (user_id, deal_url, region, currency) allows saving same URL in KZ/KZT
            db.add_favorite(
                user_id=user["id"],
                title="Hades",
                store_name="Steam",
                deal_url="https://store.steampowered.com/app/1145360/",
                sale_price_minor=250000,
                normal_price_minor=600000,
                savings=58.33,
                target_price_minor=200000,
                region="KZ",
                currency="KZT",
                store_id="steam",
                platform_game_id="1145360",
            )
            all_favs = db.list_favorites(user["id"])
            assert len(all_favs) == 3
        finally:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(upgrade_schema)))


@pytest.mark.usefixtures("isolated_database")
def test_db_scd2_price_history_lifecycle_and_null_skip():
    prod = db.upsert_product(
        "steam",
        "1145360",
        "Hades",
        "https://store.steampowered.com/app/1145360/",
    )
    t1 = datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc)
    t2 = t1 + timedelta(hours=1)
    t3 = t1 + timedelta(hours=2)
    t4 = t1 + timedelta(hours=3)
    t5 = t1 + timedelta(hours=4)

    # Missing price must be skipped and never recorded as 0
    assert db.record_price_observation(prod["id"], "US", "USD", None, None, 0, observed_at=t1) == {
        "action": "skipped_missing_price"
    }
    hist_empty = db.get_price_history(prod["id"], "US", "USD")
    assert hist_empty["point_count"] == 0
    assert hist_empty["historical_low_minor"] is None

    # Create first interval
    res1 = db.record_price_observation(prod["id"], "US", "USD", 2499, 2499, 0, observed_at=t1)
    assert res1["action"] == "created"
    hist1 = db.get_price_history(prod["id"], "US", "USD")
    assert hist1["point_count"] == 1
    assert hist1["single_point"] is True

    # Identical observation -> unchanged (no duplicate row)
    res2 = db.record_price_observation(prod["id"], "US", "USD", 2499, 2499, 0, observed_at=t2)
    assert res2 == {"action": "unchanged", "interval_id": res1["interval_id"]}

    # Older / equal observation -> ignored
    assert db.record_price_observation(prod["id"], "US", "USD", 999, 2499, 60, observed_at=t1) == {
        "action": "ignored_older",
        "interval_id": res1["interval_id"],
    }

    # Changed final price -> closes [t1, t3) and opens [t3, None)
    res3 = db.record_price_observation(prod["id"], "US", "USD", 1249, 2499, 50, observed_at=t3)
    assert res3["action"] == "updated"

    # Changed regular_price only (0% discount) -> closes [t3, t4) and opens [t4, None)
    res4 = db.record_price_observation(prod["id"], "US", "USD", 2999, 2999, 0, observed_at=t4)
    assert res4["action"] == "updated"

    # Changed discount_percent -> closes [t4, t5) and opens [t5, None)
    res5 = db.record_price_observation(prod["id"], "US", "USD", 1999, 2999, 33.34, observed_at=t5)
    assert res5["action"] == "updated"

    hist = db.get_price_history(prod["id"], "US", "USD")
    assert hist["point_count"] == 4
    assert hist["single_point"] is False
    assert hist["points"][0]["valid_to"] == t3.isoformat()
    assert hist["points"][1]["valid_from"] == t3.isoformat()
    assert hist["points"][1]["valid_to"] == t4.isoformat()
    assert hist["points"][-1]["valid_to"] is None
    assert hist["historical_low_minor"] == 1249
    assert hist["is_historical_low"] is False  # current 1999 > low 1249


@pytest.mark.usefixtures("isolated_database")
def test_db_historical_low_strictly_scoped_by_product_region_currency():
    prod = db.upsert_product(
        "steam",
        "504230",
        "Celeste",
        "https://store.steampowered.com/app/504230/",
    )
    t1 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
    db.record_price_observation(prod["id"], "US", "USD", 499, 1999, 75, observed_at=t1)
    db.record_price_observation(prod["id"], "KZ", "KZT", 250000, 520000, 52, observed_at=t1)

    assert db.get_historical_low(prod["id"], "US", "USD") == 499
    assert db.get_historical_low(prod["id"], "KZ", "KZT") == 250000

    # Favorite region isolation
    user = db.get_or_create_google_user("region-fav-sub", "rfav@example.org", "RFav")
    db.add_favorite(
        user_id=user["id"],
        title="Celeste",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/504230/",
        sale_price_minor=250000,
        normal_price_minor=520000,
        savings=52,
        target_price_minor=200000,
        region="KZ",
        currency="KZT",
    )
    assert db.favorite_deal_urls(user["id"], region="US", currency="USD") == set()
    assert db.favorite_deal_urls(user["id"], region="KZ", currency="KZT") == {
        "https://store.steampowered.com/app/504230/"
    }
    assert db.delete_favorite_by_url("https://store.steampowered.com/app/504230/", user["id"], region="US", currency="USD") is False
    assert db.delete_favorite_by_url("https://store.steampowered.com/app/504230/", user["id"], region="KZ", currency="KZT") is True


@pytest.mark.usefixtures("isolated_database")
def test_db_false_discount_queries_and_batched_catalog_ingestion():
    prod = db.upsert_product(
        "steam",
        "999001",
        "Inflated Quest",
        "https://store.steampowered.com/app/999001/",
    )
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    # Straddling interval from >90 days ago
    db.record_price_observation(prod["id"], "KZ", "KZT", 300000, 300000, 0, observed_at=now - timedelta(days=120))
    db.record_price_observation(prod["id"], "KZ", "KZT", 500000, 500000, 0, observed_at=now - timedelta(days=5))
    db.record_price_observation(prod["id"], "KZ", "KZT", 350000, 500000, 30, observed_at=now - timedelta(days=1))

    flagged, details = db.detect_false_discount(prod["id"], "KZ", "KZT")
    assert flagged is True
    assert details["previous_regular_price_minor"] == 300000
    assert details["current_regular_price_minor"] == 500000

    # Batched catalog ingestion with minimal deal dict + KZT deal + missing price deal
    batch = db.record_catalog_observations(
        [
            {
                "title": "Hades",
                "store_name": "Steam",
                "deal_url": "https://store.steampowered.com/app/1145360/",
                "sale_price": 4.99,
                "normal_price": 24.99,
                "savings": 80,
            },
            {
                "title": "Inflated Quest",
                "store_id": "steam",
                "platform_game_id": "999001",
                "deal_url": "https://store.steampowered.com/app/999001/",
                "region": "KZ",
                "currency": "KZT",
                "sale_price_minor": 350000,
                "normal_price_minor": 500000,
                "savings": 30,
            },
            {
                "title": "Coming Soon Game",
                "store_id": "steam",
                "platform_game_id": "999002",
                "deal_url": "https://store.steampowered.com/app/999002/",
                "region": "US",
                "currency": "USD",
                "sale_price": None,
                "normal_price": None,
                "savings": 0,
            },
        ],
        default_region="US",
        observed_at=now,
    )
    assert ("steam", "1145360") in batch["product_ids"]
    iq_enrich = batch["enrichments"][("steam", "999001", "KZ", "KZT")]
    assert iq_enrich["false_discount"] is True
    assert iq_enrich["historical_low_minor"] == 300000
    assert batch["observations"][("steam", "999002", "US", "USD")]["action"] == "skipped_missing_price"


@pytest.mark.usefixtures("isolated_database")
def test_db_telegram_and_notification_log_crud():
    user = db.get_or_create_google_user("tg-sub-" + uuid4().hex, "tg@example.org", "TGUser")
    other = db.get_or_create_google_user("tg-other-" + uuid4().hex, "other@example.org", "Other")

    tok = db.create_telegram_link_token(user["id"])
    assert db.consume_telegram_link_token(tok, user_id=other["id"]) is None
    assert db.consume_telegram_link_token(tok, user_id=user["id"]) == user["id"]
    assert db.consume_telegram_link_token(tok) is None  # single-use

    conn_row = db.upsert_telegram_connection(user["id"], chat_id="123456789", username="tguser")
    assert conn_row["chat_id"] == "123456789"
    assert db.get_telegram_connection(user["id"])["enabled"] is True

    fav = db.add_favorite(
        user_id=user["id"],
        title="Hades KZ",
        store_name="Steam",
        deal_url="https://store.steampowered.com/app/1145360/",
        sale_price_minor=150000,
        normal_price_minor=500000,
        savings=70,
        target_price_minor=200000,
        region="KZ",
        currency="KZT",
    )
    db.record_price_observation(fav["product_id"], "KZ", "KZT", 150000, 500000, 70)

    candidates = db.list_telegram_alert_candidates(user_id=user["id"])
    assert len(candidates) == 1
    assert candidates[0]["favorite_id"] == fav["id"]
    assert candidates[0]["candidate_price_minor"] == 150000
    assert candidates[0]["currency"] == "KZT"

    log_id = db.claim_notification_log(
        user_id=user["id"],
        rule_key=f"target_price:{fav['id']}",
        channel="telegram",
        event_key=f"interval:{candidates[0]['interval_id']}:target:200000",
        favorite_id=fav["id"],
        price_minor=150000,
        target_price_minor=200000,
        currency="KZT",
    )
    assert log_id is not None
    # Duplicate claim returns None
    assert (
        db.claim_notification_log(
            user_id=user["id"],
            rule_key=f"target_price:{fav['id']}",
            channel="telegram",
            event_key=f"interval:{candidates[0]['interval_id']}:target:200000",
        )
        is None
    )
    db.update_notification_log_status(log_id, "sent", price_minor=150000)
    db.record_notification_sent_for_interval(
        user_id=user["id"],
        rule_key=f"target_price:{fav['id']}",
        channel="telegram",
        event_key="interval:999:target:200000",
        favorite_id=fav["id"],
        price_minor=150000,
        target_price_minor=200000,
        currency="KZT",
    )

    assert db.delete_telegram_connection(user["id"]) is True
    assert db.get_telegram_connection(user["id"]) is None
