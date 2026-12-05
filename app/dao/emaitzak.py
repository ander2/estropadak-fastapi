import logging

from ..dao.db_connection import CouchDBError, get_db_connection
from ..models.emaitzak import Emaitza
from app.common.errors import NotFoundError
from app.config import DEFAULT_LOGGER

logger = logging.getLogger(DEFAULT_LOGGER)


def get_emaitza_by_id(id) -> Emaitza:
    with get_db_connection() as database:
        try:
            emaitza = database.get(id)
        except CouchDBError:
            msg = f"Emaitza document with id {id} not found"
            logging.info(msg)
            raise NotFoundError(msg)
        return Emaitza(**emaitza)


def get_emaitzak(criteria: dict, page: int, count: int) -> tuple[list[Emaitza], int]:
    start = page * count
    end = start + count
    docs = []
    total = 0
    if 'liga' in criteria:
        if criteria['liga'] == 'EUSKOTREN':
            criteria['liga'] = criteria['liga'].lower()
    with get_db_connection() as database:
        emaitzak = database.find(criteria)
        try:
            total = len(emaitzak['docs'])
            docs = emaitzak['docs'][start:end]
        except IndexError:
            return {'error': 'Bad pagination'}, 400
        return (docs, total,)


def insert_emaitza_into_db(emaitza: Emaitza) -> bool:
    emaitza_ = emaitza.model_dump(by_alias=True, exclude=("rev",))
    emaitza_["estropada_data"] = emaitza.estropada_data.isoformat()
    emaitza_["type"] = "emaitza"
    logger.info(emaitza_)
    with get_db_connection() as database:
        document = database.post(emaitza_)
        logger.info(f"{emaitza.id} document creation result: {document}")
        return document is not None


def update_emaitza_into_db(emaitza_id: str, emaitza: Emaitza) -> bool:
    emaitza_ = emaitza.model_dump()
    with get_db_connection() as database:
        document = database.get(emaitza_id)
        if document:
            emaitza_['estropada_data'] = emaitza_['estropada_data'].isoformat()
            document.update(emaitza_)
            database.put(emaitza_id, document, rev=document["_rev"])
            return True
        else:
            return None


def delete_emaitza_from_db(emaitza_id) -> bool:
    with get_db_connection() as database:
        try:
            document = database.get(emaitza_id)
            if document:
                database.delete(emaitza_id, rev=document["_rev"])
                return True
        except CouchDBError:
            logger.error(f'Emaitza document with id {emaitza_id} not found on deletion')
            return True
    return False
