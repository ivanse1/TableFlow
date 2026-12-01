from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def test_database_url():
    settings = dotenv_values(PROJECT_ROOT / ".env.test")
    database_url = settings.get("TEST_DATABASE_URL")

    if not database_url:
        raise RuntimeError(
            "Set TEST_DATABASE_URL in the project .env.test file."
        )

    url = make_url(database_url)

    expected_target = (
        url.drivername == "postgresql+psycopg"
        and url.host in {"127.0.0.1", "localhost"}
        and url.port == 5433
        and url.username == "tableflow_test"
        and url.database == "tableflow_test"
    )

    if not expected_target:
        raise RuntimeError(
            "Tests require the local tableflow_test database on port 5433."
        )

    return database_url


@pytest.fixture(scope="session")
def test_engine(test_database_url):
    engine = create_engine(
        test_database_url,
        connect_args={"connect_timeout": 5},
    )

    try:
        with engine.connect() as connection:
            database_name = connection.scalar(
                text("SELECT current_database()")
            )

            if database_name != "tableflow_test":
                raise RuntimeError("Unexpected database connection.")

            required_tables = (
                "restaurant_tables",
                "reservations",
                "reservation_tables",
            )

            for table_name in required_tables:
                exists = connection.scalar(
                    text("SELECT to_regclass(:table_name)"),
                    {"table_name": f"public.{table_name}"},
                )

                if exists is None:
                    raise RuntimeError(
                        f"Missing test database table: {table_name}"
                    )

        config = Config(str(PROJECT_ROOT / "backend" / "alembic.ini"))
        with engine.begin() as connection:
            config.attributes["connection"] = connection
            if connection.scalar(text("SELECT to_regclass('public.alembic_version')")) is None:
                # Compose initializes this dedicated test database from schema.sql (0001).
                command.stamp(config, "0001")
            command.upgrade(config, "head")

        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_session(test_engine):
    with test_engine.connect() as connection:
        transaction = connection.begin()

        try:
            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture
async def client(db_session, test_database_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_database_url)

    from dependencies import get_db
    from main import app
    from routers.auth import current_account
    from types import SimpleNamespace

    monkeypatch.setitem(app.dependency_overrides, current_account,
                        lambda: SimpleNamespace(restaurant_id=1, role='owner'))

    def override_get_db():
        yield db_session

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    transport = ASGITransport(app=app)

    async with AsyncClient(
        transport=transport,
        base_url="http://test",
    ) as test_client:
        yield test_client