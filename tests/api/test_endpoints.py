from app.config import settings
from tests.client import client


def test_info():
    response = client.get("/api/info")
    assert response.status_code == 200
    assert response.json().get("name") == "Sync-Mate-API-WS"


def test_health_reports_the_version():
    response = client.get("/health")
    assert response.json() == {"status": "ok", "version": settings.version}


def test_endless_link_is_refused_before_parsing():
    response = client.get("/api/rezka/info_movie", params={"movie_url": "https://" + "rezka" * 1000})
    assert response.status_code == 422
