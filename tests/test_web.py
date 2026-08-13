from __future__ import annotations

from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from techshorts.config import Settings
from techshorts.database import get_session
from techshorts.web.app import create_app


def test_dashboard_api_and_security_headers(
    settings: Settings,
    session_factory: sessionmaker[Session],
) -> None:
    app = create_app(settings)

    def override_session() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as client:
        created = client.post(
            "/api/jobs",
            json={"topic": "How a browser paints pixels", "category": "WEB_DEVELOPMENT"},
        )
        assert created.status_code == 201, created.text

        dashboard = client.get("/api/dashboard")
        assert dashboard.status_code == 200
        assert dashboard.json()["metrics"]["jobs_today"] == 1
        assert dashboard.json()["publishing_mode"] == "OFFLINE"
        assert "frame-ancestors 'none'" in dashboard.headers["content-security-policy"]

        detail = client.get(f"/api/jobs/{created.json()['id']}")
        assert detail.status_code == 200
        assert detail.json()["topic"] == "How a browser paints pixels"
