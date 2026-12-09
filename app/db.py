"""PostgreSQL persistence. Every write is committed as a unit or rolled back."""

import base64
import hashlib
import os
from pathlib import Path
import secrets

from cryptography.fernet import Fernet, InvalidToken
import psycopg
from psycopg.rows import dict_row


MIGRATIONS = Path(__file__).with_name("migrations")
_EPHEMERAL_SECRET = secrets.token_urlsafe(32)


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


def add_favorite(user_id, title, store_name, deal_url, sale_price, normal_price, savings, target_price=None):
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO favorites
               (user_id, title, store_name, deal_url, sale_price, normal_price, savings, target_price)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (user_id, deal_url) DO UPDATE SET
                   title = excluded.title, store_name = excluded.store_name,
                   sale_price = excluded.sale_price, normal_price = excluded.normal_price,
                   savings = excluded.savings,
                   target_price = coalesce(excluded.target_price, favorites.target_price)""",
            (user_id, title, store_name, deal_url, sale_price, normal_price, savings, target_price),
        )


def list_favorites(user_id):
    with get_connection() as conn:
        return conn.execute(
            """SELECT id, user_id, title, store_name, deal_url, sale_price::float8 AS sale_price,
                      normal_price::float8 AS normal_price, savings::float8 AS savings,
                      target_price::float8 AS target_price, created_at
               FROM favorites WHERE user_id = %s ORDER BY created_at DESC, id DESC""",
            (user_id,),
        ).fetchall()


def favorite_deal_urls(user_id):
    with get_connection() as conn:
        return {row["deal_url"] for row in conn.execute("SELECT deal_url FROM favorites WHERE user_id = %s", (user_id,))}


def delete_favorite(fid, user_id):
    with get_connection() as conn:
        return conn.execute("DELETE FROM favorites WHERE id = %s AND user_id = %s", (fid, user_id)).rowcount > 0


def delete_favorite_by_url(deal_url, user_id):
    with get_connection() as conn:
        return conn.execute("DELETE FROM favorites WHERE deal_url = %s AND user_id = %s", (deal_url, user_id)).rowcount > 0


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
