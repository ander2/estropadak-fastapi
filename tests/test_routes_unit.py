"""Route tests that stub the DAO layer, so they run without CouchDB."""
import pytest
from fastapi.testclient import TestClient

import app.config
from app.common.errors import NotFoundError
from app.main import api
from app.common.auth import access_security
from app.routes import emaitzak as emaitzak_routes

client = TestClient(api)


def auth_header():
    token = access_security.create_access_token(subject={"username": "test", "role": "user"})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def deleted(monkeypatch):
    calls = []

    def fake_delete(emaitza_id):
        calls.append(emaitza_id)
        return True

    monkeypatch.setattr(emaitzak_routes.emaitzak, "delete_emaitza_from_db", fake_delete)
    return calls


def test_delete_emaitza_requires_token(deleted):
    rv = client.delete("/emaitzak/some-id")
    assert rv.status_code in (401, 403)
    assert deleted == []


def test_delete_emaitza_with_token(deleted):
    rv = client.delete("/emaitzak/some-id", headers=auth_header())
    assert rv.status_code == 204
    assert deleted == ["some-id"]


def test_delete_emaitza_failure_is_403(monkeypatch):
    monkeypatch.setattr(emaitzak_routes.emaitzak, "delete_emaitza_from_db", lambda emaitza_id: False)
    rv = client.delete("/emaitzak/some-id", headers=auth_header())
    assert rv.status_code == 403


def test_get_missing_emaitza_is_404(monkeypatch):
    def not_found(emaitza_id):
        raise NotFoundError(f"Emaitza document with id {emaitza_id} not found")

    monkeypatch.setattr(emaitzak_routes.emaitzak, "get_emaitza_by_id", not_found)
    rv = client.get("/emaitzak/missing-id")
    assert rv.status_code == 404


@pytest.mark.parametrize("secret, password, missing", [
    ("", "pw", "JWT_SECRET_KEY"),
    ("key", "", "DBPASS"),
])
def test_startup_refuses_missing_settings(monkeypatch, secret, password, missing):
    monkeypatch.setattr(app.config, "JWT_SECRET_KEY", secret)
    monkeypatch.setitem(app.config.config, "DBPASS", password)
    with pytest.raises(RuntimeError, match=missing):
        with TestClient(api):
            pass


def test_startup_with_settings(monkeypatch):
    monkeypatch.setattr(app.config, "JWT_SECRET_KEY", "key")
    monkeypatch.setitem(app.config.config, "DBPASS", "pw")
    with TestClient(api):
        pass


# --- 6. GET /emaitzak criteria --------------------------------------------------

@pytest.mark.parametrize("params", [{}, {"criteria": "not json"}, {"criteria": "5"}, {"criteria": "{}", "page": -1}])
def test_get_emaitzak_rejects_bad_query(params):
    rv = client.get("/emaitzak", params=params)
    assert rv.status_code == 400


# --- 7. /estatistikak -------------------------------------------------------------

@pytest.mark.parametrize("params", [
    {"stat": "points"},
    {"stat": "points", "league": "ACT"},
    {"stat": "rank", "team": "Orio"},
    {"stat": "rank", "league": "ACT"},
    {"stat": "ages", "team": "Orio"},
    {"stat": "ages", "league": "ACT"},
])
def test_estatistikak_missing_params_is_400(params):
    rv = client.get("/estatistikak", params=params)
    assert rv.status_code == 400
    assert "specify" in rv.json()["detail"]


def test_cumulative_stats_without_year(monkeypatch):
    from app.logic import estatistikak as estatistikak_logic

    monkeypatch.setattr(estatistikak_logic.estatistikak, "get_sailkapenak_by_league", lambda league: [
        {"_id": "rank_ACT_2022", "stats": {"Orio": {"cumulative": [3, 7]}}},
        {"_id": "rank_ACT_2023", "stats": {"Kaiku": {"cumulative": [1]}}},
    ])
    rv = client.get("/estatistikak", params={"stat": "cumulative", "league": "ACT", "team": "Orio"})
    assert rv.status_code == 200
    assert rv.json() == {"total": 1, "docs": [{"key": "Orio", "values": [
        {"label": 2022, "x": 0, "value": 3},
        {"label": 2022, "x": 1, "value": 7},
    ]}]}
