import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app import db, main


@pytest.fixture(scope="session", autouse=True)
def test_safety_env():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("LIBRARY_SYNC_INTERVAL_SECONDS", "0")
        env.setenv("PRICE_ALERT_INTERVAL_SECONDS", "0")
        env.setenv("TELEGRAM_BOT_TOKEN", "")
        yield


@pytest.fixture(scope="session")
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
            env.setenv("PRICE_ALERT_INTERVAL_SECONDS", "0")
            env.setenv("TELEGRAM_BOT_TOKEN", "")
            db.init_db()
            yield schema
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
