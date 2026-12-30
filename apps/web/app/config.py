from collections.abc import Mapping

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def database_url(env: Mapping[str, str]) -> URL:
    profile = env.get("APP_ENV")
    if profile in ("test", "development"):
        if env.get("DATABASE_URL"):
            raise ValueError("Local profiles cannot use DATABASE_URL")
        dev_port = int(env.get("DEV_DB_PORT", "55432"))
        test_port = int(env.get("TEST_DB_PORT", "55433"))
        if dev_port == test_port or not (1 <= dev_port <= 65535 and 1 <= test_port <= 65535):
            raise ValueError("Use two distinct local PostgreSQL ports")
        test = profile == "test"
        name = "cykord_test" if test else "cykord_dev"
        password = env.get("TEST_DB_PASSWORD" if test else "DEV_DB_PASSWORD")
        if not password or password == env.get("DEV_DB_PASSWORD" if test else "TEST_DB_PASSWORD"):
            raise ValueError("Distinct local database credentials required")
        return URL.create(
            "postgresql+psycopg",
            username=name,
            password=password,
            host="127.0.0.1",
            port=test_port if test else dev_port,
            database=name,
        )
    if profile not in ("staging", "production"):
        raise ValueError("Set APP_ENV explicitly")
    try:
        url = make_url(env.get("DATABASE_URL", ""))
    except (ArgumentError, ValueError):
        raise ValueError("Invalid database configuration") from None
    if not (
        url.drivername in ("postgresql", "postgresql+psycopg")
        and url.password
        and url.username
        and url.host
        and url.database
        and url.query.get("sslmode") == "verify-full"
    ):
        raise ValueError("Authenticated PostgreSQL with verified TLS required")
    return url.set(drivername="postgresql+psycopg")
