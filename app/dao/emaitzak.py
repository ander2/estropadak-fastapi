import logging

from ..dao.db_connection import CouchDBNotFound, get_db_connection
from ..models.emaitzak import Emaitza
from app.common.errors import NotFoundError
from app.config import DEFAULT_LOGGER

logger = logging.getLogger(DEFAULT_LOGGER)


def get_emaitza_by_id(id) -> Emaitza:
    with get_db_connection() as database:
        try:
            emaitza = database.get(id)
        except CouchDBNotFound:
            msg = f"Emaitza document with id {id} not found"
            logging.info(msg)
            raise NotFoundError(msg)
        return Emaitza(**emaitza)


# _find returns only 25 documents unless told otherwise; this is "all of them".
FIND_ALL_LIMIT = 1_000_000


def get_emaitzak(criteria: dict, page: int, count: int) -> tuple[list[Emaitza], int]:
    if criteria.get('liga') == 'EUSKOTREN':
        criteria['liga'] = 'euskotren'
    with get_db_connection() as database:
        # Count every match (ids only), then fetch just the requested page.
        matches = database.find(criteria, fields=['_id'], limit=FIND_ALL_LIMIT)
        total = len(matches['docs'])
        page_ = database.find(criteria, skip=page * count, limit=count)
        return (page_['docs'], total,)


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
    # id/rev are the document's own _id/_rev: keep them out of the body.
    emaitza_ = emaitza.model_dump(exclude={'id', 'rev'})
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
        except CouchDBNotFound:
            logger.error(f'Emaitza document with id {emaitza_id} not found on deletion')
            return True
    return False
