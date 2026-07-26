from collections.abc import Generator

import app.models  # noqa: F401 - registers every table on Base.metadata
import fakeredis.aioredis
import pytest
from app.integrations.db import get_db
from app.models import Base
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

SIGNOZ_WEBHOOK_SECRET = "test-signoz-secret"
SIGNOZ_WEBHOOK_BASIC_AUTH_USER = "test-signoz-user"
SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD = "test-signoz-password"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SIGNOZ_WEBHOOK_SECRET", SIGNOZ_WEBHOOK_SECRET)
    monkeypatch.setenv("SIGNOZ_WEBHOOK_BASIC_AUTH_USER", SIGNOZ_WEBHOOK_BASIC_AUTH_USER)
    monkeypatch.setenv("SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD", SIGNOZ_WEBHOOK_BASIC_AUTH_PASSWORD)
    # PyGithub's AppAuth only parses/uses these lazily on an actual API call,
    # so dummy values are enough to construct a GitHubClient in tests that
    # exercise its PR/workflow methods against a fake `repo`.
    monkeypatch.setenv("GITHUB_APP_ID", "12345")
    monkeypatch.setenv("GITHUB_APP_PRIVATE_KEY", "test-private-key")


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    # StaticPool + check_same_thread=False: a single shared connection, so
    # the schema created here is visible from the TestClient's worker thread
    # too — plain `sqlite:///:memory:` gives every new connection its own
    # empty database, which silently breaks cross-thread/cross-connection
    # access to a fixture-scoped in-memory DB.
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def fake_redis() -> fakeredis.aioredis.FakeRedis:
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture
def client(db_session, fake_redis) -> Generator[TestClient, None, None]:
    """A FastAPI TestClient wired to the in-memory `db_session` and
    `fake_redis` fixtures instead of real Postgres/Redis, so contract tests
    exercise real route/dependency wiring without needing live infra
    (Constitution Principle II). Deliberately NOT used as a context manager —
    that would run `main.py`'s `lifespan` and try to reach real
    Postgres/Redis, which don't exist in the test environment."""
    from app.main import app

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.state.redis = fake_redis
    yield TestClient(app)
    app.dependency_overrides.clear()
