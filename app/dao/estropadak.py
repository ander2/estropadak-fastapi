import logging

from app.common.errors import NotFoundError
from app.models.estropada_type import EstropadaTypeEnum

from .db_connection import CouchDBError, get_db_connection
from ..models.estropadak import Estropada, EstropadakList
from app.config import DEFAULT_LOGGER, PAGE_SIZE

logger = logging.getLogger(DEFAULT_LOGGER)


def get_estropada_by_id(id) -> Estropada:
    with get_db_connection() as database:
        try:
            estropada = database.get(id)
            estropada['data'] = estropada['data'].replace(' ', 'T')
            if estropada['liga'] == 'euskotren':
                estropada['liga'] = estropada['liga'].upper()
        except CouchDBError:
            msg = f"Estropada document with id {id} not found"
            logging.info(msg)
            raise NotFoundError(msg)
        return Estropada(**estropada)


def get_estropadak_by_league_year(league=None, year=None, page=0, count=PAGE_SIZE) -> EstropadakList:
    logging.info("League:%s and year: %s", league, year)
    print("League:%s and year: %s", league, year)
    start = []
    end = []
    if league:
        league = league.upper()
        if league.lower() == 'euskotren':
            league = league.lower()
        start.append(league)
        end.append(league)

    if year:
        yearz = "{}".format(year)
        fyearz = "{}z".format(year)
        start.append(yearz)
        end.append(fyearz)
    else:
        end = ["{}z".format(league)]

    with get_db_connection() as database:
        logger.debug(f"Querying DB {start}-{end}")
        res = database.view(
            "estropadak",
            "all",
            start_key=start,
            end_key=end,
            reduce=True,
        )
        rows = res['rows']
        logger.debug(rows)
        result = []
        if len(rows) > 0:
            doc_count = rows[0]['value']
        else:
            doc_count = 0
        if doc_count > 0:
            res = database.view(
                "estropadak",
                "all",
                start_key=start,
                end_key=end,
                include_docs=True,
                reduce=False,
                skip=count * page,
                limit=count)
            for row in res['rows']:
                estropada = Estropada(**row['doc'])
                estropada.liga = EstropadaTypeEnum(estropada.liga.upper())
                result.append(estropada)

        return {
            'total': doc_count,
            'docs': result
        }


def get_estropadak_by_year(year, page=0, count=20) -> EstropadakList:
    start = [year]
    end = [year + 1]
    result = []
    with get_db_connection() as database:
        try:
            res = database.view(
                "estropadak",
                "by_year",
                start_key=start,
                end_key=end,
                reduce=True)
            rows = res.get('rows', [{'value': 0}])
            if len(rows) > 0:
                doc_count = rows[0]['value']
            else:
                doc_count = 0
                result = []
            if doc_count > 0:
                res = database.view(
                    "estropadak",
                    "by_year",
                    start_key=start,
                    end_key=end,
                    include_docs=True,
                    reduce=False,
                    skip=count*page,
                    limit=count)
                for row in res['rows']:
                    estropada = Estropada(**row['doc'])
                    if estropada.liga == 'euskotren':
                        estropada.liga = estropada.liga.upper()
                    result.append(estropada)
        except KeyError as e:
            msg = "Error listing estropadak by year: %s"
            logger.exception(msg, e, exc_info=True)
            return {'error': 'Estropadak not found'}, 404
        return {
            'total': doc_count,
            'docs': result
        }


def get_estropadak(**kwargs) -> EstropadakList:
    if kwargs.get('year') and not kwargs.get('league'):
        return get_estropadak_by_year(**kwargs)
    else:
        return get_estropadak_by_league_year(**kwargs)


def insert_estropada_into_db(estropada: Estropada) -> Estropada:
    if estropada.liga == 'EUSKOTREN':
        estropada.liga = estropada.liga.lower()
    with get_db_connection() as database:
        _estropada = estropada.model_dump(by_alias=True, exclude=('rev',))
        _estropada["data"] = _estropada["data"].isoformat()
        _estropada["type"] = "estropada"
        new_estropada_result = database.post(_estropada)
        new_estropada = database.get(new_estropada_result["id"])
        return Estropada(**new_estropada)


def update_estropada_into_db(estropada_id: str, estropada: Estropada):
    with get_db_connection() as database:
        doc = database.get(estropada_id)
        doc['izena'] = estropada.izena
        doc['data'] = estropada.data.isoformat()
        doc['liga'] = estropada.liga
        if doc['liga'] == 'EUSKOTREN':
            estropada['liga'] = estropada.liga.lower()
        doc['lekua'] = estropada.lekua
        doc['sailkapena'] = [sailk.model_dump() for sailk in estropada.sailkapena]
        if hasattr(estropada, 'bi_jardunaldiko_bandera'):
            doc['bi_jardunaldiko_bandera'] = estropada.bi_jardunaldiko_bandera
        if hasattr(estropada, 'related_estropada'):
            doc['related_estropada'] = estropada.related_estropada
        if hasattr(estropada, 'jardunaldia'):
            doc['jardunaldia'] = estropada.jardunaldia
        if hasattr(estropada, 'kategoriak'):
            doc['kategoriak'] = estropada.kategoriak
        if hasattr(estropada, 'urla'):
            doc['urla'] = estropada.urla
        database.put(estropada_id, doc)


def delete_estropada_from_db(estropada_id) -> None:
    with get_db_connection() as database:
        try:
            document = database.get(estropada_id)
            if document:
                database.delete(estropada_id, rev=document["_rev"])
        except CouchDBError:
            logging.info(f"Deleting document with id {estropada_id} was not found")