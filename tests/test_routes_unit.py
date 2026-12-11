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


# --- Database errors reach the client with a useful status --------------------------

import asyncio
import contextlib
from datetime import datetime

import httpx

import app.common.auth as auth_module
import app.main as main_module
from app.dao import emaitzak as emaitzak_dao
from app.dao import years as years_dao
from app.dao.db_connection import CouchDBError, CouchDBNotFound
from app.logic import estropadak as estropadak_logic


def broken_db(monkeypatch, module, error):
    class DB:
        def __getattr__(self, name):
            def fail(*args, **kwargs):
                raise error
            return fail

    @contextlib.contextmanager
    def connection():
        yield DB()

    monkeypatch.setattr(module, "get_db_connection", connection)


def test_db_auth_failure_is_502_not_404(monkeypatch):
    broken_db(monkeypatch, emaitzak_dao, CouchDBError(401, "unauthorized", "Name or password is incorrect."))
    rv = client.get("/emaitzak/some-id")
    assert rv.status_code == 502
    assert rv.json() == {"detail": "Database error"}


def test_put_missing_emaitza_is_404(monkeypatch):
    broken_db(monkeypatch, emaitzak_dao, CouchDBNotFound(404, "not_found", "missing"))
    rv = client.put("/emaitzak/missing-id", headers=auth_header(), json={
        "estropada_data": "2023-07-01T17:00:00", "estropada_id": "e1", "estropada_izena": "Test",
        "kalea": 1, "liga": "ACT", "talde_izen_normalizatua": "Orio", "talde_izena": "Orio",
        "tanda_postua": 1, "tanda": 1})
    assert rv.status_code == 404


ESTROPADA = {"izena": "Test Bandera", "data": "2023-07-01T17:00:00", "liga": "ACT"}


def test_post_existing_estropada_is_409(monkeypatch):
    def conflict(estropada):
        raise CouchDBError(409, "conflict", "Document update conflict.")

    monkeypatch.setattr(estropadak_logic.estropadak, "insert_estropada_into_db", conflict)
    rv = client.post("/estropadak", headers=auth_header(), json=ESTROPADA)
    assert rv.status_code == 409


def test_post_estropada_not_created_is_406(monkeypatch):
    async def not_created(estropada):
        return None

    monkeypatch.setattr(estropadak_logic.EstropadakLogic, "create_estropada", not_created)
    rv = client.post("/estropadak", headers=auth_header(), json=ESTROPADA)
    assert rv.status_code == 406


def test_active_year_db_error_is_502(monkeypatch):
    broken_db(monkeypatch, years_dao, CouchDBError(500, "internal", "boom"))
    rv = client.get("/active_year")
    assert rv.status_code == 502


# --- GET /sailkapenak parameters --------------------------------------------------------

@pytest.mark.parametrize("params", [{}, {"year": 2020}, {"league": "ACT", "year": datetime.now().year + 1}])
def test_sailkapenak_bad_params_is_400(params):
    rv = client.get("/sailkapenak", params=params)
    assert rv.status_code == 400


# --- /auth ---------------------------------------------------------------------------------

def stub_credentials(monkeypatch, result):
    async def check(username, password):
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(main_module, "check_couchdb_credentials", check)


def test_auth_with_valid_credentials_returns_working_token(monkeypatch, deleted):
    stub_credentials(monkeypatch, True)
    rv = client.post("/auth", json={"username": "u", "password": "p"})
    assert rv.status_code == 200
    token = rv.json()["access_token"]
    rv = client.delete("/emaitzak/some-id", headers={"Authorization": f"Bearer {token}"})
    assert rv.status_code == 204


def test_auth_with_invalid_credentials_is_401(monkeypatch):
    stub_credentials(monkeypatch, False)
    rv = client.post("/auth", json={"username": "u", "password": "wrong"})
    assert rv.status_code == 401


def test_auth_when_db_unreachable_is_502(monkeypatch):
    stub_credentials(monkeypatch, httpx.ConnectError("refused"))
    rv = client.post("/auth", json={"username": "u", "password": "p"})
    assert rv.status_code == 502


@pytest.mark.parametrize("status, body, expected", [
    (200, {"ok": True, "name": "u", "roles": []}, True),
    (401, {"error": "unauthorized", "reason": "Name or password is incorrect."}, False),
])
def test_check_couchdb_credentials(monkeypatch, status, body, expected):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(status, json=body)

    real_client = httpx.AsyncClient
    monkeypatch.setattr(auth_module.httpx, "AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    monkeypatch.setitem(auth_module.config, "COUCHDB", "http://couch.test:5984/")

    assert asyncio.run(auth_module.check_couchdb_credentials("u", "p")) is expected
    assert str(seen[0].url) == "http://couch.test:5984/_session"
    assert seen[0].content == b"name=u&password=p"


# --- GET /years ----------------------------------------------------------------------

@pytest.mark.parametrize("params", [{}, {"historial": "true"}, {"historial": "false"}])
def test_get_all_years_ignores_historial(monkeypatch, params):
    monkeypatch.setattr(years_dao, "get_years_from_db", lambda: {
        "_id": "years", "_rev": "1-a", "act": [2023, 2024], "euskotren": [2024], "unknown": [2000]})
    rv = client.get("/years", params=params)
    assert rv.status_code == 200
    assert rv.json() == [{"name": "ACT", "years": [2023, 2024]}, {"name": "EUSKOTREN", "years": [2024]}]
