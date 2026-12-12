"""PostgreSQL persistence. Every write is committed as a unit or rolled back."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import secrets
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
import psycopg
from psycopg.rows import dict_row

from .money import (
    derive_store_id,
    extract_external_id,
    minor_to_major,
    normalize_currency,
    normalize_region,
    to_minor_units,
)


MIGRATIONS = Path(__file__).with_name("migrations")
_EPHEMERAL_SECRET = secrets.token_urlsafe(32)
FALSE_DISCOUNT_LOOKBACK_DAYS = 90


def _fernet() -> Fernet:
    secret = os.getenv("SESSION_SECRET") or _EPHEMERAL_SECRET
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def _encrypt_token(token: str | None) -> str | None:
    if not token:
        return None
    return _fernet().encrypt(token.encode("utf-8")).decode("ascii")


def _decrypt_token(ciphertext: str | None) -> str | None:
    if not ciphertext:
        return None
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def get_connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("Set DATABASE_URL to a PostgreSQL connection URL")
    return psycopg.connect(url, connect_timeout=5, row_factory=dict_row)


def _use_conn(conn):
    if conn is not None:
        return _ExistingConnection(conn)
    return get_connection()


class _ExistingConnection:
    def __init__(self, conn):
        self._conn = conn

    def __enter__(self):
        return self._conn

    def __exit__(self, exc_type, exc, tb):
        return False


def init_db():
    migrations = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
    with get_connection() as conn:
        # Serialize concurrent startup in the same database.
        conn.execute("SELECT pg_advisory_xact_lock(929045128)")
        conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
        )""")
        applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        if applied - {migration.stem for migration in migrations}:
            raise RuntimeError("The database requires a newer application release")
        for migration in migrations:
            if migration.stem not in applied:
                conn.execute(migration.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (migration.stem,))


def check_db():
    expected = {migration.stem for migration in MIGRATIONS.glob("*.sql")}
    with get_connection() as conn:
        applied = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        if applied != expected:
            raise RuntimeError("Database migration required")


def get_or_create_google_user(subject, email, name):
    with get_connection() as conn:
        return conn.execute(
            """INSERT INTO users (google_subject, email, name) VALUES (%s, %s, %s)
               ON CONFLICT (google_subject) DO UPDATE SET email = excluded.email, name = excluded.name
               RETURNING id, email, name""",
            (subject, email, name or ""),
        ).fetchone()


def _digest(token):
    return hashlib.sha256(token.encode("utf-8")).digest()


def create_session(user_id, ttl_seconds=2592000):
    token = secrets.token_urlsafe(32)
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
        conn.execute(
            """INSERT INTO sessions (token_hash, user_id, expires_at)
               VALUES (%s, %s, now() + make_interval(secs => %s))""",
            (_digest(token), user_id, ttl_seconds),
        )
    return token


def get_session_user(token):
    if not token:
        return None
    with get_connection() as conn:
        return conn.execute(
            """SELECT u.id, u.email, u.name FROM users u JOIN sessions s ON s.user_id = u.id
               WHERE s.token_hash = %s AND s.expires_at > now()""", (_digest(token),)
        ).fetchone()


def delete_session(token):
    if token:
        with get_connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s", (_digest(token),))


def upsert_product(store_id, external_id, title, deal_url, conn=None):
    clean_store = str(store_id or "unknown").strip().lower() or "unknown"
    clean_external = str(external_id or "").strip()
    if not clean_external:
        raise ValueError("external_id cannot be empty")
    clean_title = str(title or clean_external).strip()[:512]
    clean_url = str(deal_url or "").strip()
    with _use_conn(conn) as c:
        return c.execute(
            """INSERT INTO products (store_id, external_id, title, deal_url)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (store_id, external_id) DO UPDATE SET
                   title = COALESCE(NULLIF(excluded.title, ''), products.title),
                   deal_url = COALESCE(NULLIF(excluded.deal_url, ''), products.deal_url),
                   updated_at = now()
               RETURNING id, store_id, external_id, title, deal_url""",
            (clean_store, clean_external, clean_title, clean_url),
        ).fetchone()


def add_favorite(
    user_id,
    title,
    store_name,
    deal_url,
    sale_price=None,
    normal_price=None,
    savings=0,
    target_price=None,
    region="US",
    currency=None,
    store_id=None,
    platform_game_id=None,
    sale_price_minor=None,
    normal_price_minor=None,
    target_price_minor=None,
):
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)
    eff_store_id = derive_store_id(store_id, store_name)
    eff_external_id = extract_external_id(eff_store_id, platform_game_id, None, deal_url)

    eff_sale_minor = (
        int(sale_price_minor)
        if sale_price_minor is not None
        else to_minor_units(sale_price)
    )
    if eff_sale_minor is None:
        raise ValueError("sale_price or sale_price_minor is required")
    if eff_sale_minor < 0:
        raise ValueError("sale_price_minor cannot be negative")

    eff_normal_minor = (
        int(normal_price_minor)
        if normal_price_minor is not None
        else to_minor_units(normal_price)
    )
    if eff_normal_minor is None:
        eff_normal_minor = eff_sale_minor
    if eff_normal_minor < 0:
        raise ValueError("normal_price_minor cannot be negative")

    eff_target_minor = (
        int(target_price_minor)
        if target_price_minor is not None
        else to_minor_units(target_price)
    )
    if eff_target_minor is not None and eff_target_minor < 0:
        raise ValueError("target_price_minor cannot be negative")

    eff_savings = round(max(0.0, min(100.0, float(savings or 0.0))), 2)
    clean_platform_game_id = str(platform_game_id).strip() if platform_game_id not in (None, "") else None
    if clean_platform_game_id is None and eff_store_id == "steam" and eff_external_id.isdigit():
        clean_platform_game_id = eff_external_id

    with get_connection() as conn:
        product = upsert_product(eff_store_id, eff_external_id, title, deal_url, conn=conn)
        return conn.execute(
            """INSERT INTO favorites (
                   user_id, product_id, store_id, platform_game_id,
                   title, store_name, deal_url, region, currency,
                   sale_price_minor, normal_price_minor, savings, target_price_minor
               )
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (user_id, deal_url, region, currency) DO UPDATE SET
                   product_id = COALESCE(excluded.product_id, favorites.product_id),
                   store_id = COALESCE(excluded.store_id, favorites.store_id),
                   platform_game_id = COALESCE(excluded.platform_game_id, favorites.platform_game_id),
                   title = excluded.title,
                   store_name = excluded.store_name,
                   sale_price_minor = excluded.sale_price_minor,
                   normal_price_minor = excluded.normal_price_minor,
                   savings = excluded.savings,
                   target_price_minor = coalesce(excluded.target_price_minor, favorites.target_price_minor)
               RETURNING id, user_id, product_id, store_id, platform_game_id,
                         title, store_name, deal_url, region, currency,
                         sale_price_minor, normal_price_minor, target_price_minor,
                         savings::float8 AS savings, created_at""",
            (
                user_id,
                product["id"],
                eff_store_id,
                clean_platform_game_id,
                title,
                store_name,
                deal_url,
                norm_region,
                norm_currency,
                eff_sale_minor,
                eff_normal_minor,
                eff_savings,
                eff_target_minor,
            ),
        ).fetchone()


def list_favorites(user_id):
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, product_id, store_id, platform_game_id,
                      title, store_name, deal_url, region, currency,
                      sale_price_minor, normal_price_minor, target_price_minor,
                      ROUND(sale_price_minor / 100.0, 2)::float8 AS sale_price,
                      ROUND(normal_price_minor / 100.0, 2)::float8 AS normal_price,
                      savings::float8 AS savings,
                      CASE WHEN target_price_minor IS NOT NULL
                           THEN ROUND(target_price_minor / 100.0, 2)::float8
                           ELSE NULL
                      END AS target_price,
                      created_at
               FROM favorites
               WHERE user_id = %s
               ORDER BY created_at DESC, id DESC""",
            (user_id,),
        ).fetchall()


def favorite_deal_urls(user_id, region=None, currency=None):
    clauses = ["user_id = %s"]
    params = [user_id]
    if region is not None:
        norm_region = normalize_region(region)
        clauses.append("region = %s")
        params.append(norm_region)
        if currency is not None:
            clauses.append("currency = %s")
            params.append(normalize_currency(currency, norm_region))
    elif currency is not None:
        clauses.append("currency = %s")
        params.append(normalize_currency(currency))
    query = f"SELECT deal_url FROM favorites WHERE {' AND '.join(clauses)}"
    with get_connection() as conn:
        return {row["deal_url"] for row in conn.execute(query, params)}


def delete_favorite(fid, user_id):
    with get_connection() as conn:
        return conn.execute("DELETE FROM favorites WHERE id = %s AND user_id = %s", (fid, user_id)).rowcount > 0


def delete_favorite_by_url(deal_url, user_id, region=None, currency=None):
    clauses = ["deal_url = %s", "user_id = %s"]
    params = [deal_url, user_id]
    if region is not None:
        norm_region = normalize_region(region)
        clauses.append("region = %s")
        params.append(norm_region)
        if currency is not None:
            clauses.append("currency = %s")
            params.append(normalize_currency(currency, norm_region))
    elif currency is not None:
        clauses.append("currency = %s")
        params.append(normalize_currency(currency))
    query = f"DELETE FROM favorites WHERE {' AND '.join(clauses)}"
    with get_connection() as conn:
        return conn.execute(query, params).rowcount > 0


def _normalize_observed_at(observed_at: Optional[datetime]) -> datetime:
    if observed_at is None:
        return datetime.now(timezone.utc)
    if observed_at.tzinfo is None:
        return observed_at.replace(tzinfo=timezone.utc)
    return observed_at.astimezone(timezone.utc)


def record_price_observation(
    product_id: int,
    region: str,
    currency: str,
    final_price_minor: Optional[int],
    regular_price_minor: Optional[int],
    discount_percent: float,
    observed_at: Optional[datetime] = None,
    conn=None,
) -> dict:
    """Record a single SCD Type 2 price observation for (product_id, region, currency)."""
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)

    if final_price_minor is None:
        return {"action": "skipped_missing_price"}

    final_minor = int(final_price_minor)
    if final_minor < 0:
        raise ValueError("final_price_minor cannot be negative")

    reg_minor = int(regular_price_minor) if regular_price_minor is not None else None
    if reg_minor is not None and reg_minor < 0:
        raise ValueError("regular_price_minor cannot be negative")

    obs_ts = _normalize_observed_at(observed_at)
    discount = round(max(0.0, min(100.0, float(discount_percent or 0.0))), 2)

    with _use_conn(conn) as c:
        locked = c.execute("SELECT id FROM products WHERE id = %s FOR UPDATE", (product_id,)).fetchone()
        if not locked:
            raise ValueError(f"Unknown product_id: {product_id}")

        current = c.execute(
            """SELECT id, final_price_minor, regular_price_minor, discount_percent, valid_from, valid_to, observed_at
               FROM price_history
               WHERE product_id = %s AND region = %s AND currency = %s AND valid_to IS NULL
               FOR UPDATE""",
            (product_id, norm_region, norm_currency),
        ).fetchone()

        if current is not None:
            if obs_ts <= _normalize_observed_at(current["valid_from"]):
                return {"action": "ignored_older", "interval_id": current["id"]}

            if (
                current["final_price_minor"] == final_minor
                and current["regular_price_minor"] == reg_minor
                and round(float(current["discount_percent"]), 2) == discount
            ):
                c.execute(
                    "UPDATE price_history SET observed_at = GREATEST(observed_at, %s) WHERE id = %s",
                    (obs_ts, current["id"]),
                )
                return {"action": "unchanged", "interval_id": current["id"]}

            c.execute("UPDATE price_history SET valid_to = %s WHERE id = %s", (obs_ts, current["id"]))
        else:
            latest_row = c.execute(
                """SELECT MAX(COALESCE(valid_to, valid_from)) AS latest_ts
                   FROM price_history
                   WHERE product_id = %s AND region = %s AND currency = %s""",
                (product_id, norm_region, norm_currency),
            ).fetchone()
            latest_ts = latest_row["latest_ts"] if latest_row else None
            if latest_ts is not None and obs_ts <= _normalize_observed_at(latest_ts):
                return {"action": "ignored_older"}

        new_row = c.execute(
            """INSERT INTO price_history (
                   product_id, region, currency,
                   final_price_minor, regular_price_minor, discount_percent,
                   valid_from, valid_to, observed_at
               )
               VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s)
               RETURNING id""",
            (
                product_id,
                norm_region,
                norm_currency,
                final_minor,
                reg_minor,
                discount,
                obs_ts,
                obs_ts,
            ),
        ).fetchone()
        return {"action": "updated" if current else "created", "interval_id": new_row["id"]}


def evaluate_false_discount(intervals, lookback_days: int = FALSE_DISCOUNT_LOOKBACK_DAYS):
    """
    Pure helper: detect inflated base price before/during a discount within lookback_days.

    Expects chronological or arbitrary-order intervals with valid_from, valid_to,
    regular_price_minor, final_price_minor, discount_percent.
    """
    if not intervals:
        return False, None

    ordered = sorted(intervals, key=lambda iv: _normalize_observed_at(iv["valid_from"]))
    current = ordered[-1]
    if current.get("valid_to") is not None:
        return False, None

    disc = float(current.get("discount_percent") or 0.0)
    curr_final = current.get("final_price_minor")
    curr_reg = current.get("regular_price_minor")
    if disc <= 0 or curr_final is None or curr_reg is None or curr_final >= curr_reg:
        return False, None

    current_vf = _normalize_observed_at(current["valid_from"])
    cutoff = current_vf - timedelta(days=lookback_days)

    prior = []
    for iv in ordered[:-1]:
        vf = _normalize_observed_at(iv["valid_from"])
        vt_raw = iv.get("valid_to")
        vt = _normalize_observed_at(vt_raw) if vt_raw is not None else None
        if vf < current_vf and (vt is None or vt > cutoff) and iv.get("regular_price_minor") is not None:
            prior.append(iv)

    if not prior:
        return False, None

    start_idx = 0
    for idx, iv in enumerate(prior):
        if iv["regular_price_minor"] > curr_reg:
            start_idx = idx + 1

    lower_priors = [iv for iv in prior[start_idx:] if iv["regular_price_minor"] < curr_reg]
    if not lower_priors:
        return False, None

    prev_reg = min(iv["regular_price_minor"] for iv in lower_priors)
    details = {
        "previous_regular_price_minor": prev_reg,
        "current_regular_price_minor": curr_reg,
        "previous_regular_price": minor_to_major(prev_reg),
        "current_regular_price": minor_to_major(curr_reg),
        "increase_percent": round((curr_reg - prev_reg) * 100.0 / prev_reg, 2) if prev_reg > 0 else None,
        "lookback_days": lookback_days,
    }
    return True, details


detect_false_discount_from_intervals = evaluate_false_discount


def get_historical_low(product_id: int, region: str = "US", currency: Optional[str] = None, conn=None) -> Optional[int]:
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)
    with _use_conn(conn) as c:
        row = c.execute(
            """SELECT MIN(final_price_minor) AS low_minor
               FROM price_history
               WHERE product_id = %s AND region = %s AND currency = %s
                 AND final_price_minor IS NOT NULL""",
            (product_id, norm_region, norm_currency),
        ).fetchone()
        return row["low_minor"] if row else None


def detect_false_discount(
    product_id: int,
    region: str = "US",
    currency: Optional[str] = None,
    lookback_days: int = FALSE_DISCOUNT_LOOKBACK_DAYS,
    conn=None,
):
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)
    with _use_conn(conn) as c:
        active = c.execute(
            """SELECT id, final_price_minor, regular_price_minor, discount_percent, valid_from, valid_to
               FROM price_history
               WHERE product_id = %s AND region = %s AND currency = %s AND valid_to IS NULL""",
            (product_id, norm_region, norm_currency),
        ).fetchone()
        if not active:
            return False, None

        disc = float(active.get("discount_percent") or 0.0)
        if (
            disc <= 0
            or active["final_price_minor"] is None
            or active["regular_price_minor"] is None
            or active["final_price_minor"] >= active["regular_price_minor"]
        ):
            return False, None

        prior = c.execute(
            """SELECT id, final_price_minor, regular_price_minor, discount_percent, valid_from, valid_to
               FROM price_history
               WHERE product_id = %s
                 AND region = %s
                 AND currency = %s
                 AND valid_from < %s
                 AND (valid_to IS NULL OR valid_to > %s - make_interval(days => %s))
               ORDER BY valid_from ASC""",
            (product_id, norm_region, norm_currency, active["valid_from"], active["valid_from"], int(lookback_days)),
        ).fetchall()

        return evaluate_false_discount([*prior, active], lookback_days=lookback_days)


def get_price_history(product_id: int, region: str = "US", currency: Optional[str] = None, conn=None) -> dict:
    norm_region = normalize_region(region)
    norm_currency = normalize_currency(currency, norm_region)
    with _use_conn(conn) as c:
        rows = c.execute(
            """SELECT id, final_price_minor, regular_price_minor, discount_percent, valid_from, valid_to, observed_at
               FROM price_history
               WHERE product_id = %s AND region = %s AND currency = %s
               ORDER BY valid_from ASC, id ASC""",
            (product_id, norm_region, norm_currency),
        ).fetchall()

        points = [
            {
                "final_price_minor": r["final_price_minor"],
                "regular_price_minor": r["regular_price_minor"],
                "final_price": minor_to_major(r["final_price_minor"]),
                "regular_price": minor_to_major(r["regular_price_minor"]),
                "discount_percent": round(float(r["discount_percent"]), 2),
                "valid_from": _normalize_observed_at(r["valid_from"]).isoformat(),
                "valid_to": _normalize_observed_at(r["valid_to"]).isoformat() if r["valid_to"] else None,
            }
            for r in rows
        ]

        non_null_prices = [r["final_price_minor"] for r in rows if r["final_price_minor"] is not None]
        low_minor = min(non_null_prices) if non_null_prices else None
        active = next((r for r in reversed(rows) if r["valid_to"] is None), None)
        current_final = active["final_price_minor"] if active else None
        is_low = bool(current_final is not None and low_minor is not None and current_final <= low_minor)

        false_discount, false_discount_details = evaluate_false_discount(rows)

        return {
            "product_id": product_id,
            "region": norm_region,
            "currency": norm_currency,
            "points": points,
            "point_count": len(points),
            "single_point": len(points) == 1,
            "historical_low_minor": low_minor,
            "historical_low": minor_to_major(low_minor),
            "is_historical_low": is_low,
            "false_discount": false_discount,
            "false_discount_details": false_discount_details,
        }


def get_product_by_external(store_id: str, external_id: str, conn=None) -> Optional[dict]:
    clean_store = str(store_id or "unknown").strip().lower() or "unknown"
    clean_external = str(external_id or "").strip()
    if not clean_external:
        return None
    with _use_conn(conn) as c:
        return c.execute(
            """SELECT id, store_id, external_id, title, deal_url, created_at, updated_at
               FROM products
               WHERE store_id = %s AND external_id = %s""",
            (clean_store, clean_external),
        ).fetchone()


def get_deals_history_summary(keys, lookback_days: int = FALSE_DISCOUNT_LOOKBACK_DAYS, conn=None) -> dict:
    """Batch-fetch historical low & false discount metadata for (product_id, region, currency) keys."""
    normalized_keys = []
    seen = set()
    for pid, region, currency in keys:
        if pid is None:
            continue
        norm_region = normalize_region(region)
        norm_currency = normalize_currency(currency, norm_region)
        key = (int(pid), norm_region, norm_currency)
        if key not in seen:
            seen.add(key)
            normalized_keys.append(key)

    if not normalized_keys:
        return {}

    product_ids = sorted({k[0] for k in normalized_keys})
    with _use_conn(conn) as c:
        low_rows = c.execute(
            """SELECT product_id, region, currency, MIN(final_price_minor) AS low_minor
               FROM price_history
               WHERE product_id = ANY(%s) AND final_price_minor IS NOT NULL
               GROUP BY product_id, region, currency""",
            (product_ids,),
        ).fetchall()
        low_map = {
            (r["product_id"], r["region"], r["currency"]): r["low_minor"]
            for r in low_rows
        }

        hist_rows = c.execute(
            """WITH active AS (
                   SELECT product_id, region, currency, valid_from
                   FROM price_history
                   WHERE product_id = ANY(%s) AND valid_to IS NULL
               )
               SELECT ph.id, ph.product_id, ph.region, ph.currency,
                      ph.final_price_minor, ph.regular_price_minor, ph.discount_percent,
                      ph.valid_from, ph.valid_to
               FROM price_history ph
               JOIN active a
                 ON a.product_id = ph.product_id
                AND a.region = ph.region
                AND a.currency = ph.currency
               WHERE ph.valid_to IS NULL
                  OR (ph.valid_from < a.valid_from
                      AND ph.valid_to > a.valid_from - make_interval(days => %s))
               ORDER BY ph.product_id, ph.region, ph.currency, ph.valid_from ASC""",
            (product_ids, int(lookback_days)),
        ).fetchall()

        grouped: dict[tuple[int, str, str], list[dict]] = {}
        for r in hist_rows:
            k = (r["product_id"], r["region"], r["currency"])
            grouped.setdefault(k, []).append(r)

        summary = {}
        for key in normalized_keys:
            pid, norm_region, norm_currency = key
            low_minor = low_map.get(key)
            intervals = grouped.get(key, [])
            active = next((iv for iv in reversed(intervals) if iv["valid_to"] is None), None)
            current_final = active["final_price_minor"] if active else None
            is_low = bool(current_final is not None and low_minor is not None and current_final <= low_minor)
            false_disc, false_disc_details = evaluate_false_discount(intervals, lookback_days=lookback_days)
            summary[key] = {
                "product_id": pid,
                "region": norm_region,
                "currency": norm_currency,
                "historical_low_minor": low_minor,
                "historical_low": minor_to_major(low_minor),
                "is_historical_low": is_low,
                "false_discount": false_disc,
                "false_discount_details": false_disc_details,
            }
        return summary


def record_catalog_observations(
    deals,
    default_region: str = "US",
    default_currency: Optional[str] = None,
    observed_at: Optional[datetime] = None,
) -> dict:
    """
    Persist a batch of catalog deals into products & price_history in ONE transaction.

    Deduplicates and sorts deterministically by (store_id, external_id, region, currency)
    before acquiring FOR UPDATE locks to prevent deadlocks.
    """
    def_region = normalize_region(default_region)
    def_currency = normalize_currency(default_currency, def_region)
    obs_ts = _normalize_observed_at(observed_at)

    deduped: dict[tuple[str, str, str, str], dict] = {}
    for deal in deals or []:
        store_id = derive_store_id(deal.get("store_id"), deal.get("store_name"))
        external_id = extract_external_id(
            store_id,
            deal.get("platform_game_id"),
            deal.get("steam_app_id"),
            deal.get("deal_url"),
        )
        if not external_id:
            continue

        deal_region = normalize_region(deal.get("region") or def_region)
        if deal.get("currency"):
            deal_currency = normalize_currency(deal.get("currency"), deal_region)
        elif deal.get("region"):
            deal_currency = normalize_currency(None, deal_region)
        else:
            deal_currency = def_currency

        final_minor = deal.get("sale_price_minor")
        if final_minor is None and deal.get("sale_price") is not None:
            final_minor = to_minor_units(deal.get("sale_price"))

        reg_minor = deal.get("normal_price_minor")
        if reg_minor is None and deal.get("normal_price") is not None:
            reg_minor = to_minor_units(deal.get("normal_price"))
        if reg_minor is None and final_minor is not None:
            reg_minor = final_minor

        discount = round(max(0.0, min(100.0, float(deal.get("savings") or 0.0))), 2)
        title = str(deal.get("title") or external_id).strip()[:512]
        deal_url = str(deal.get("deal_url") or "").strip()

        key = (store_id, external_id, deal_region, deal_currency)
        if key not in deduped:
            deduped[key] = {
                "store_id": store_id,
                "external_id": external_id,
                "region": deal_region,
                "currency": deal_currency,
                "title": title,
                "deal_url": deal_url,
                "final_price_minor": final_minor,
                "regular_price_minor": reg_minor,
                "discount_percent": discount,
            }

    if not deduped:
        return {"product_ids": {}, "enrichments": {}, "observations": {}}

    sorted_keys = sorted(deduped.keys())
    unique_products = sorted({(k[0], k[1]) for k in sorted_keys})

    product_ids: dict[tuple[str, str], int] = {}
    observations: dict[tuple[str, str, str, str], dict] = {}
    summary_keys: list[tuple[int, str, str]] = []

    with get_connection() as conn:
        for store_id, external_id in unique_products:
            sample = next(
                deduped[k]
                for k in sorted_keys
                if k[0] == store_id and k[1] == external_id
            )
            prod = upsert_product(
                store_id,
                external_id,
                sample["title"],
                sample["deal_url"],
                conn=conn,
            )
            product_ids[(store_id, external_id)] = prod["id"]

        for key in sorted_keys:
            item = deduped[key]
            pid = product_ids[(item["store_id"], item["external_id"])]
            obs = record_price_observation(
                product_id=pid,
                region=item["region"],
                currency=item["currency"],
                final_price_minor=item["final_price_minor"],
                regular_price_minor=item["regular_price_minor"],
                discount_percent=item["discount_percent"],
                observed_at=obs_ts,
                conn=conn,
            )
            observations[key] = obs
            summary_keys.append((pid, item["region"], item["currency"]))

        raw_summary = get_deals_history_summary(summary_keys, conn=conn)

    enrichments: dict[tuple[str, str, str, str], dict] = {}
    for key in sorted_keys:
        store_id, external_id, reg, curr = key
        pid = product_ids[(store_id, external_id)]
        enrichments[key] = raw_summary.get(
            (pid, reg, curr),
            {
                "product_id": pid,
                "region": reg,
                "currency": curr,
                "historical_low_minor": None,
                "historical_low": None,
                "is_historical_low": False,
                "false_discount": False,
                "false_discount_details": None,
            },
        )

    return {
        "product_ids": product_ids,
        "enrichments": enrichments,
        "observations": observations,
    }


# --- Telegram & Notification Log Helpers ---

def create_telegram_link_token(user_id: int, ttl_minutes: int = 15) -> str:
    token = secrets.token_urlsafe(32)
    with get_connection() as conn:
        conn.execute("DELETE FROM telegram_link_tokens WHERE expires_at <= now()")
        conn.execute(
            """INSERT INTO telegram_link_tokens (token_hash, user_id, expires_at)
               VALUES (%s, %s, now() + make_interval(mins => %s))""",
            (_digest(token), user_id, int(ttl_minutes)),
        )
    return token


def consume_telegram_link_token(token: str, user_id: Optional[int] = None) -> Optional[int]:
    if not token:
        return None
    with get_connection() as conn:
        conn.execute("DELETE FROM telegram_link_tokens WHERE expires_at <= now()")
        if user_id is not None:
            row = conn.execute(
                """DELETE FROM telegram_link_tokens
                   WHERE token_hash = %s AND user_id = %s AND expires_at > now()
                   RETURNING user_id""",
                (_digest(token), user_id),
            ).fetchone()
        else:
            row = conn.execute(
                """DELETE FROM telegram_link_tokens
                   WHERE token_hash = %s AND expires_at > now()
                   RETURNING user_id""",
                (_digest(token),),
            ).fetchone()
        return row["user_id"] if row else None


def get_telegram_connection(user_id: int) -> Optional[dict]:
    with get_connection() as conn:
        return conn.execute(
            """SELECT user_id, chat_id, username, enabled, connected_at
               FROM telegram_connections
               WHERE user_id = %s""",
            (user_id,),
        ).fetchone()


def upsert_telegram_connection(
    user_id: int,
    chat_id: str,
    username: Optional[str] = None,
    enabled: bool = True,
) -> dict:
    with get_connection() as conn:
        return conn.execute(
            """INSERT INTO telegram_connections (user_id, chat_id, username, enabled, connected_at)
               VALUES (%s, %s, %s, %s, now())
               ON CONFLICT (user_id) DO UPDATE SET
                   chat_id = excluded.chat_id,
                   username = excluded.username,
                   enabled = excluded.enabled,
                   connected_at = now()
               RETURNING user_id, chat_id, username, enabled, connected_at""",
            (user_id, str(chat_id), username, bool(enabled)),
        ).fetchone()


def delete_telegram_connection(user_id: int) -> bool:
    with get_connection() as conn:
        return conn.execute(
            "DELETE FROM telegram_connections WHERE user_id = %s",
            (user_id,),
        ).rowcount > 0


def list_telegram_alert_candidates(user_id: Optional[int] = None) -> list[dict]:
    clauses = [
        "f.target_price_minor IS NOT NULL",
        "COALESCE(ph.final_price_minor, f.sale_price_minor) IS NOT NULL",
        "COALESCE(ph.final_price_minor, f.sale_price_minor) < f.target_price_minor",
    ]
    params = []
    if user_id is not None:
        clauses.append("f.user_id = %s")
        params.append(int(user_id))

    query = f"""SELECT f.id AS favorite_id,
                       f.user_id,
                       f.product_id,
                       f.store_id,
                       f.store_name,
                       f.platform_game_id,
                       f.title,
                       f.deal_url,
                       f.region,
                       f.currency,
                       f.sale_price_minor AS favorite_sale_price_minor,
                       f.target_price_minor,
                       tc.chat_id,
                       tc.username AS telegram_username,
                       p.external_id,
                       ph.id AS interval_id,
                       ph.final_price_minor AS history_price_minor,
                       COALESCE(ph.final_price_minor, f.sale_price_minor) AS candidate_price_minor
                FROM favorites f
                JOIN telegram_connections tc
                  ON tc.user_id = f.user_id AND tc.enabled = true
                LEFT JOIN products p
                  ON p.id = f.product_id
                LEFT JOIN price_history ph
                  ON ph.product_id = f.product_id
                 AND ph.region = f.region
                 AND ph.currency = f.currency
                 AND ph.valid_to IS NULL
                WHERE {' AND '.join(clauses)}
                ORDER BY f.user_id, f.id"""
    with get_connection() as conn:
        return conn.execute(query, params).fetchall()


def claim_notification_log(
    user_id: int,
    rule_key: str,
    channel: str,
    event_key: str,
    favorite_id: Optional[int] = None,
    price_minor: Optional[int] = None,
    target_price_minor: Optional[int] = None,
    currency: Optional[str] = None,
    stale_pending_minutes: int = 15,
) -> Optional[int]:
    with get_connection() as conn:
        inserted = conn.execute(
            """INSERT INTO notification_log (
                   user_id, rule_key, channel, event_key, favorite_id,
                   status, price_minor, target_price_minor, currency
               )
               VALUES (%s, %s, %s, %s, %s, 'pending', %s, %s, %s)
               ON CONFLICT (user_id, rule_key, channel, event_key) DO NOTHING
               RETURNING id""",
            (user_id, rule_key, channel, event_key, favorite_id, price_minor, target_price_minor, currency),
        ).fetchone()
        if inserted:
            return inserted["id"]

        reclaimed = conn.execute(
            """UPDATE notification_log
               SET status = 'pending',
                   favorite_id = COALESCE(%s, favorite_id),
                   price_minor = %s,
                   target_price_minor = %s,
                   currency = %s,
                   error_detail = NULL,
                   created_at = now()
               WHERE user_id = %s
                 AND rule_key = %s
                 AND channel = %s
                 AND event_key = %s
                 AND status = 'pending'
                 AND created_at <= now() - make_interval(mins => %s)
               RETURNING id""",
            (
                favorite_id,
                price_minor,
                target_price_minor,
                currency,
                user_id,
                rule_key,
                channel,
                event_key,
                int(stale_pending_minutes),
            ),
        ).fetchone()
        return reclaimed["id"] if reclaimed else None


def update_notification_log_status(
    log_id: int,
    status: str,
    price_minor: Optional[int] = None,
    error_detail: Optional[str] = None,
) -> None:
    if status not in {"pending", "sent", "cancelled_stale", "failed"}:
        raise ValueError(f"Invalid notification status: {status!r}")
    with get_connection() as conn:
        if status == "sent":
            conn.execute(
                """UPDATE notification_log
                   SET status = 'sent',
                       price_minor = COALESCE(%s, price_minor),
                       error_detail = NULL,
                       sent_at = now()
                   WHERE id = %s""",
                (price_minor, log_id),
            )
        else:
            conn.execute(
                """UPDATE notification_log
                   SET status = %s,
                       price_minor = COALESCE(%s, price_minor),
                       error_detail = %s
                   WHERE id = %s""",
                (status, price_minor, error_detail, log_id),
            )


def record_notification_sent_for_interval(
    user_id: int,
    rule_key: str,
    channel: str,
    event_key: str,
    favorite_id: Optional[int] = None,
    price_minor: Optional[int] = None,
    target_price_minor: Optional[int] = None,
    currency: Optional[str] = None,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO notification_log (
                   user_id, rule_key, channel, event_key, favorite_id,
                   status, price_minor, target_price_minor, currency, sent_at
               )
               VALUES (%s, %s, %s, %s, %s, 'sent', %s, %s, %s, now())
               ON CONFLICT (user_id, rule_key, channel, event_key) DO NOTHING""",
            (user_id, rule_key, channel, event_key, favorite_id, price_minor, target_price_minor, currency),
        )


UPSERT_SYNCED_GAME = """INSERT INTO owned_games
    (user_id, platform, platform_game_id, title, playtime_minutes, synced_at)
    VALUES (%s, %s, %s, %s, %s, now())
    ON CONFLICT (user_id, platform, platform_game_id)
    DO UPDATE SET
        title = excluded.title,
        playtime_minutes = excluded.playtime_minutes,
        synced_at = now()"""


def list_connected_accounts(user_id):
    with get_connection() as conn:
        return conn.execute(
            """SELECT a.id, a.platform, a.platform_user_id,
                      coalesce(a.display_name, a.platform_user_id) AS display_name,
                      a.verified_at, a.last_synced_at, a.sync_error,
                      (SELECT count(*)::int FROM owned_games g
                       WHERE g.user_id = a.user_id AND g.platform = a.platform) AS games_count
               FROM connected_accounts a
               WHERE a.user_id = %s
               ORDER BY a.platform""",
            (user_id,),
        ).fetchall()


def create_link_flow(session, platform):
    state = secrets.token_urlsafe(32)
    with get_connection() as conn:
        conn.execute("DELETE FROM game_link_flows WHERE expires_at <= now()")
        row = conn.execute("""INSERT INTO game_link_flows(state_hash, session_hash, platform, expires_at)
            SELECT %s, token_hash, %s, least(expires_at, now() + interval '10 minutes')
            FROM sessions WHERE token_hash = %s AND expires_at > now()
            ON CONFLICT(session_hash, platform) DO UPDATE SET
                state_hash = excluded.state_hash, expires_at = excluded.expires_at
            RETURNING state_hash""", (_digest(state), platform, _digest(session))).fetchone()
        return state if row else None


def consume_link_flow(session, platform, state):
    with get_connection() as conn:
        return bool(conn.execute("""DELETE FROM game_link_flows f USING sessions s
            WHERE f.session_hash = s.token_hash AND f.state_hash = %s AND f.session_hash = %s
              AND f.platform = %s AND f.expires_at > now() AND s.expires_at > now()
            RETURNING s.user_id""", (_digest(state), _digest(session), platform)).fetchone())


def save_verified_account(
    session,
    platform,
    subject,
    display_name,
    access_token=None,
    refresh_token=None,
    expires_in=None,
):
    enc_access = _encrypt_token(access_token)
    enc_refresh = _encrypt_token(refresh_token)
    ttl = int(expires_in) if expires_in is not None and int(expires_in) > 0 else None

    with get_connection() as conn:
        user = conn.execute("""SELECT user_id FROM sessions
            WHERE token_hash = %s AND expires_at > now() FOR SHARE""", (_digest(session),)).fetchone()
        if not user:
            return None
        user_id = user["user_id"]

        existing = conn.execute(
            "SELECT platform_user_id FROM connected_accounts WHERE user_id = %s AND platform = %s FOR UPDATE",
            (user_id, platform),
        ).fetchone()
        account_switched = bool(existing and existing["platform_user_id"] != subject)
        if account_switched:
            conn.execute("DELETE FROM owned_games WHERE user_id = %s AND platform = %s", (user_id, platform))

        row = conn.execute(
            """INSERT INTO connected_accounts (
                   user_id, platform, platform_user_id, display_name, verified_at,
                   encrypted_access_token, encrypted_refresh_token, token_expires_at,
                   last_synced_at, sync_error
               )
               VALUES (
                   %s, %s, %s, %s, now(),
                   %s, %s,
                   CASE WHEN %s::int IS NOT NULL THEN now() + make_interval(secs => %s::int) ELSE NULL END,
                   NULL, NULL
               )
               ON CONFLICT (user_id, platform) DO UPDATE SET
                   platform_user_id = excluded.platform_user_id,
                   display_name = excluded.display_name,
                   verified_at = now(),
                   encrypted_access_token = coalesce(excluded.encrypted_access_token,
                       CASE WHEN connected_accounts.platform_user_id = excluded.platform_user_id
                            THEN connected_accounts.encrypted_access_token ELSE NULL END),
                   encrypted_refresh_token = coalesce(excluded.encrypted_refresh_token,
                       CASE WHEN connected_accounts.platform_user_id = excluded.platform_user_id
                            THEN connected_accounts.encrypted_refresh_token ELSE NULL END),
                   token_expires_at = CASE
                       WHEN excluded.token_expires_at IS NOT NULL THEN excluded.token_expires_at
                       WHEN connected_accounts.platform_user_id = excluded.platform_user_id THEN connected_accounts.token_expires_at
                       ELSE NULL
                   END,
                   last_synced_at = CASE
                       WHEN connected_accounts.platform_user_id = excluded.platform_user_id THEN connected_accounts.last_synced_at
                       ELSE NULL
                   END,
                   sync_error = NULL
               RETURNING id, user_id, platform, platform_user_id""",
            (user_id, platform, subject, display_name, enc_access, enc_refresh, ttl, ttl),
        ).fetchone()
        return row


def _hydrate_account(row):
    if not row:
        return None
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "platform": row["platform"],
        "platform_user_id": row["platform_user_id"],
        "display_name": row["display_name"],
        "access_token": _decrypt_token(row["encrypted_access_token"]),
        "refresh_token": _decrypt_token(row["encrypted_refresh_token"]),
        "token_expires_at": row["token_expires_at"],
        "last_synced_at": row["last_synced_at"],
    }


def get_user_accounts_for_sync(user_id, platform=None, stale_seconds=0):
    clauses = ["user_id = %s", "verified_at IS NOT NULL"]
    params = [user_id]
    if platform:
        clauses.append("platform = %s")
        params.append(platform)
    if stale_seconds > 0:
        clauses.append("(last_synced_at IS NULL OR last_synced_at <= now() - make_interval(secs => %s))")
        params.append(int(stale_seconds))
    query = f"""SELECT id, user_id, platform, platform_user_id, display_name,
                       encrypted_access_token, encrypted_refresh_token,
                       token_expires_at, last_synced_at
                FROM connected_accounts
                WHERE {' AND '.join(clauses)}
                ORDER BY platform"""
    with get_connection() as conn:
        return [_hydrate_account(r) for r in conn.execute(query, params).fetchall()]


def get_stale_accounts_for_sync(stale_seconds=300, limit=25):
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT id, user_id, platform, platform_user_id, display_name,
                      encrypted_access_token, encrypted_refresh_token,
                      token_expires_at, last_synced_at
               FROM connected_accounts
               WHERE verified_at IS NOT NULL
                 AND (sync_error IS NULL OR sync_error = 'unavailable')
                 AND (last_synced_at IS NULL OR last_synced_at <= now() - make_interval(secs => %s))
               ORDER BY last_synced_at ASC NULLS FIRST
               LIMIT %s""",
            (int(stale_seconds), int(limit)),
        ).fetchall()
        return [_hydrate_account(r) for r in rows]


def update_account_tokens(account_id, access_token, refresh_token=None, expires_in=None):
    enc_access = _encrypt_token(access_token)
    enc_refresh = _encrypt_token(refresh_token)
    ttl = int(expires_in) if expires_in is not None and int(expires_in) > 0 else None
    with get_connection() as conn:
        conn.execute(
            """UPDATE connected_accounts
               SET encrypted_access_token = %s,
                   encrypted_refresh_token = coalesce(%s, encrypted_refresh_token),
                   token_expires_at = CASE WHEN %s::int IS NOT NULL THEN now() + make_interval(secs => %s::int) ELSE NULL END,
                   sync_error = NULL
               WHERE id = %s""",
            (enc_access, enc_refresh, ttl, ttl, account_id),
        )


def set_account_sync_error(account_id, error_code):
    with get_connection() as conn:
        conn.execute(
            "UPDATE connected_accounts SET sync_error = %s WHERE id = %s",
            (error_code, account_id),
        )


def reconcile_platform_library(user_id, platform, platform_user_id, games):
    """Mirror the remote platform's owned games: add new, update existing, remove refunded/revoked."""
    deduped = {}
    for g in games:
        gid = str(g.get("platform_game_id") or "").strip()
        if not gid:
            continue
        title = str(g.get("title") or gid).strip()[:512]
        playtime = max(0, int(g.get("playtime_minutes") or 0))
        prev = deduped.get(gid)
        if prev is None or playtime >= prev[1]:
            deduped[gid] = (title, playtime)

    with get_connection() as conn:
        linked = conn.execute(
            """SELECT id FROM connected_accounts
               WHERE user_id = %s AND platform = %s AND platform_user_id = %s AND verified_at IS NOT NULL
               FOR UPDATE""",
            (user_id, platform, platform_user_id),
        ).fetchone()
        if not linked:
            return None

        if deduped:
            with conn.cursor() as cur:
                cur.executemany(
                    UPSERT_SYNCED_GAME,
                    [
                        (user_id, platform, gid, title, playtime)
                        for gid, (title, playtime) in deduped.items()
                    ],
                )
            removed = conn.execute(
                """DELETE FROM owned_games
                   WHERE user_id = %s AND platform = %s AND NOT (platform_game_id = ANY(%s))""",
                (user_id, platform, list(deduped.keys())),
            ).rowcount
        else:
            removed = conn.execute(
                "DELETE FROM owned_games WHERE user_id = %s AND platform = %s",
                (user_id, platform),
            ).rowcount

        conn.execute(
            "UPDATE connected_accounts SET last_synced_at = now(), sync_error = NULL WHERE id = %s",
            (linked["id"],),
        )
        return {"games_count": len(deduped), "removed_count": removed}


def delete_account(user_id, account_id):
    """Unlink a connected gaming profile and remove its synced library games."""
    with get_connection() as conn:
        deleted = conn.execute(
            "DELETE FROM connected_accounts WHERE user_id = %s AND id = %s RETURNING platform",
            (user_id, account_id),
        ).fetchone()
        if not deleted:
            return False
        conn.execute(
            "DELETE FROM owned_games WHERE user_id = %s AND platform = %s",
            (user_id, deleted["platform"]),
        )
        return True


def list_owned_games(user_id):
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, platform, platform_game_id, title, playtime_minutes, created_at, synced_at
               FROM owned_games
               WHERE user_id = %s
               ORDER BY platform, title, id""",
            (user_id,),
        ).fetchall()


def owned_game_keys(user_id):
    with get_connection() as conn:
        return {(r["platform"], r["platform_game_id"].lower()) for r in conn.execute(
            "SELECT platform, platform_game_id FROM owned_games WHERE user_id = %s", (user_id,)
        )}


if __name__ == "__main__":
    init_db()
