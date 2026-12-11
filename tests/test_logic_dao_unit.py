"""Logic and DAO tests against a fake CouchDB, so they run without a server."""
import asyncio
import contextlib
import copy
from datetime import datetime

import pytest

from app.common.errors import NotFoundError
from app.dao import emaitzak as emaitzak_dao
from app.dao import estatistikak as estatistikak_dao
from app.dao import estropadak as estropadak_dao
from app.dao import sailkapenak as sailkapenak_dao
from app.dao import taldeak as taldeak_dao
from app.dao.db_connection import CouchDBError, CouchDBNotFound
from app.logic import emaitzak as emaitzak_logic
from app.logic import estropadak as estropadak_logic
from app.logic.estropadak import EstropadakLogic
from app.models.emaitzak import Emaitza, EmbedEmaitza
from app.models.estropada_type import EstropadaTypeEnum
from app.models.estropadak import Estropada


class FakeDB:
    """Just enough of app.dao.db_connection.CouchDB for these tests."""

    def __init__(self, docs=None, error=None):
        self.docs = {d['_id']: d for d in (docs or [])}
        self.error = error  # raise this from every call, to simulate a server problem
        self.requested = []
        self.saved = {}

    def get(self, doc_id):
        self.requested.append(doc_id)
        if self.error:
            raise self.error
        if doc_id not in self.docs:
            raise CouchDBNotFound(404, 'not_found', 'missing')
        return copy.deepcopy(self.docs[doc_id])

    def put(self, doc_id, doc, rev=None):
        self.saved[doc_id] = doc
        return {'ok': True, 'id': doc_id}

    def find(self, selector, fields=None, skip=0, limit=25):
        # Like CouchDB: 25 documents unless a limit is given.
        matched = [d for d in self.docs.values() if all(d.get(k) == v for k, v in selector.items())]
        page = matched[skip:skip + limit]
        if fields:
            page = [{k: d[k] for k in fields} for d in page]
        return {'docs': page}


@pytest.fixture()
def fake_db(monkeypatch):
    def install(*modules, docs=None, error=None):
        db = FakeDB(docs, error)

        @contextlib.contextmanager
        def connection():
            yield db

        for module in modules:
            monkeypatch.setattr(module, 'get_db_connection', connection)
        return db
    return install


def make_estropada(**overrides):
    fields = dict(
        izena='Test Bandera',
        data=datetime(2023, 7, 1, 17, 0),
        liga=EstropadaTypeEnum.ACT,
        sailkapena=[EmbedEmaitza(talde_izena='Orio', kalea=1, tanda=1, tanda_postua=1, denbora='20:00,00')],
    )
    fields.update(overrides)
    return Estropada(**fields)


# --- 4. PUT /estropadak ------------------------------------------------------

@pytest.fixture()
def update_stubs(monkeypatch):
    calls = {'updated': [], 'inserted': [], 'estropada': []}
    monkeypatch.setattr(emaitzak_logic.taldeak, 'get_talde_izena', lambda name: name)
    monkeypatch.setattr(emaitzak_logic.emaitzak, 'update_emaitza_into_db',
                        lambda emaitza_id, emaitza: calls['updated'].append((emaitza_id, emaitza)) or True)
    monkeypatch.setattr(emaitzak_logic.emaitzak, 'insert_emaitza_into_db',
                        lambda emaitza: calls['inserted'].append(emaitza) or True)
    monkeypatch.setattr(estropadak_logic.estropadak, 'update_estropada_into_db',
                        lambda estropada_id, estropada: calls['estropada'].append(estropada_id))
    return calls


def test_update_estropada_saves_new_values_of_existing_emaitza(monkeypatch, update_stubs):
    monkeypatch.setattr(estropadak_logic.emaitzak, 'get_emaitza_by_id', lambda emaitza_id: object())
    asyncio.run(EstropadakLogic.update_estropada('2023-07-01_ACT_Test-Bandera', make_estropada()))

    [(emaitza_id, emaitza)] = update_stubs['updated']
    assert emaitza_id == '2023-07-01_ACT_Orio'
    assert emaitza.denbora == '20:00,00'
    assert emaitza.estropada_id == '2023-07-01_ACT_Test-Bandera'
    assert update_stubs['inserted'] == []
    assert update_stubs['estropada'] == ['2023-07-01_ACT_Test-Bandera']


def test_update_estropada_creates_missing_emaitza(monkeypatch, update_stubs):
    def not_found(emaitza_id):
        raise NotFoundError(emaitza_id)

    monkeypatch.setattr(estropadak_logic.emaitzak, 'get_emaitza_by_id', not_found)
    asyncio.run(EstropadakLogic.update_estropada('2023-07-01_ACT_Test-Bandera', make_estropada()))

    [emaitza] = update_stubs['inserted']
    assert emaitza.id == '2023-07-01_ACT_Orio'
    assert update_stubs['updated'] == []


def test_update_estropada_into_db_saves_all_editable_fields(fake_db):
    db = fake_db(estropadak_dao, docs=[{'_id': 'e1', '_rev': '1-a', 'type': 'estropada'}])
    estropada = make_estropada(liga=EstropadaTypeEnum.EUSKOTREN, puntuagarria=False, oharrak='Suspended')

    estropadak_dao.update_estropada_into_db('e1', estropada)

    doc = db.saved['e1']
    assert doc['puntuagarria'] is False
    assert doc['oharrak'] == 'Suspended'
    assert doc['liga'] == 'euskotren'
    assert doc['_rev'] == '1-a'


def test_update_emaitza_into_db_keeps_id_and_rev_out_of_body(fake_db):
    db = fake_db(emaitzak_dao, docs=[{'_id': 'r1', '_rev': '3-c', 'type': 'emaitza'}])
    emaitza = Emaitza(estropada_data=datetime(2023, 7, 1), estropada_id='e1', estropada_izena='Test',
                      kalea=1, liga='ACT', talde_izen_normalizatua='Orio', talde_izena='Orio',
                      tanda_postua=1, tanda=1)

    emaitzak_dao.update_emaitza_into_db('r1', emaitza)

    doc = db.saved['r1']
    assert 'id' not in doc and 'rev' not in doc
    assert doc['_id'] == 'r1' and doc['_rev'] == '3-c'


# --- 5. Leagues with categories -----------------------------------------------

@pytest.mark.parametrize('league, category, key', [
    (EstropadaTypeEnum.GBL, 'Senior Gizonak', 'rank_GBL_2023_senior_gizonak'),
    ('gbl', 'JN', 'rank_GBL_2023_jn'),
    (EstropadaTypeEnum.GBL, None, 'rank_GBL_2023'),
    (EstropadaTypeEnum.ACT, 'JN', 'rank_ACT_2023'),
])
def test_get_rank_key(league, category, key):
    assert sailkapenak_dao.get_rank_key(league, 2023, category) == key


def test_sailkapena_lookups_use_category_document(fake_db):
    db = fake_db(sailkapenak_dao, estatistikak_dao, docs=[{'_id': 'rank_BBL_2023_jn', 'stats': {}}])

    assert sailkapenak_dao.get_sailkapena_by_league_year(EstropadaTypeEnum.BBL, 2023, 'JN')['total'] == 1
    assert estatistikak_dao.get_sailkapena_by_league_year(EstropadaTypeEnum.BBL, 2023, 'JN') is not None
    assert db.requested == ['rank_BBL_2023_jn', 'rank_BBL_2023_jn']


# --- 6. GET /emaitzak pagination ----------------------------------------------

def test_get_emaitzak_counts_past_25_and_pages(fake_db):
    docs = [{'_id': f'r{i:02}', 'type': 'emaitza', 'liga': 'ACT'} for i in range(60)]
    fake_db(emaitzak_dao, docs=docs)

    page, total = emaitzak_dao.get_emaitzak({'liga': 'ACT'}, page=1, count=20)

    assert total == 60
    assert [d['_id'] for d in page] == [f'r{i:02}' for i in range(20, 40)]


# --- Only a CouchDB 404 means "not found" -----------------------------------------

def test_db_errors_other_than_404_are_not_reported_as_not_found(fake_db):
    fake_db(emaitzak_dao, estropadak_dao, error=CouchDBError(401, 'unauthorized', 'Name or password is incorrect.'))
    with pytest.raises(CouchDBError) as raised:
        emaitzak_dao.get_emaitza_by_id('r1')
    assert raised.value.status_code == 401
    with pytest.raises(CouchDBError):
        estropadak_dao.delete_estropada_from_db('e1')


def test_missing_documents_are_still_not_found(fake_db):
    fake_db(emaitzak_dao, estatistikak_dao)
    with pytest.raises(NotFoundError):
        emaitzak_dao.get_emaitza_by_id('missing')
    assert emaitzak_dao.delete_emaitza_from_db('missing') is True
    assert estatistikak_dao.get_sailkapena_by_league_year('ACT', 2023, None) is None


# --- get_taldeak with names it does not know ----------------------------------------

TEAM_NAMES = {'_id': 'talde_izenak2', '_rev': '1-x',
              'Orio': {'acronym': 'ORI', 'alt_names': ['Orio', 'ORIO']}}


def test_get_taldeak_with_unknown_team_in_rank(fake_db):
    fake_db(taldeak_dao, docs=[TEAM_NAMES, {'_id': 'rank_ACT_2023', 'stats': {'Orio': {}, 'Orio B': {}}}])
    teams = taldeak_dao.get_taldeak('ACT', 2023)
    assert [t['name'] for t in teams] == ['Orio', 'Orio B']
    assert teams[0]['short'] == 'ORI'
    assert teams[1]['short'].startswith('ORI')


def test_get_taldeak_with_unknown_team_in_league_list(fake_db):
    fake_db(taldeak_dao, docs=[TEAM_NAMES, {'_id': 'taldeak_act', 'taldeak': ['Orio', 'Newcomer']}])
    teams = taldeak_dao.get_taldeak('ACT')
    assert teams[1] == {'name': 'Newcomer', 'alt_names': ['Newcomer'], 'short': None}


def test_get_taldeak_uses_category_rank(fake_db):
    db = fake_db(taldeak_dao, docs=[TEAM_NAMES, {'_id': 'rank_GBL_2023_senior_gizonak', 'stats': {'Orio': {}}}])
    assert len(taldeak_dao.get_taldeak('GBL', 2023, 'Senior Gizonak')) == 1
    assert 'rank_GBL_2023_senior_gizonak' in db.requested
