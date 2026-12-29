import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="tca-test-")
os.environ.update({
    # TEST_DATABASE_URL permite ejecutar la suite contra PostgreSQL+PostGIS+pgvector (base desechable).
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db", "STORAGE_DIR": _tmp, "SECRET_KEY": "test-secret",
    "ADMIN_EMAIL": "admin@test.local", "ADMIN_PASSWORD": "Admin-Test-123", "ANTHROPIC_API_KEY": "",
    "GOOGLE_PLACES_API_KEY": "", "WEBHOOK_URL": "", "EMBEDDINGS_PROVIDER": "local",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import ensure_admin, seed_demo_curriculum  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database():
    if engine.dialect.name == "postgresql":
        from alembic import command
        from alembic.config import Config

        Base.metadata.drop_all(engine)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
        command.upgrade(Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")), "head")
    else:
        Base.metadata.create_all(engine)
    db = SessionLocal()
    ensure_admin(db)
    seed_demo_curriculum(db)
    db.close()
    yield


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture(scope="session")
def admin_headers(client):
    r = client.post("/api/auth/login", data={"username": "admin@test.local", "password": "Admin-Test-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def reader_headers(client, admin_headers):
    client.post("/api/users", headers=admin_headers,
                json={"email": "lector@example.com", "full_name": "Lector", "password": "Lector-123", "role": "lector"})
    r = client.post("/api/auth/login", data={"username": "lector@example.com", "password": "Lector-123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
