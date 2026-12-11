import contextlib
import functools
import logging
from urllib.parse import quote

import httpx

from app.config import config, DEFAULT_LOGGER

logger = logging.getLogger(DEFAULT_LOGGER)


class CouchDBError(Exception):
    """Raised when CouchDB answers with a non-2xx status code."""

    def __init__(self, status_code: int, error: str, reason: str):
        self.status_code = status_code
        self.error = error
        self.reason = reason
        super().__init__(f"{status_code} {error}: {reason}")


class CouchDBNotFound(CouchDBError):
    """Raised when CouchDB answers 404: the document, view or database does not exist."""


class CouchDB:
    """Minimal client for one CouchDB database, over its HTTP API."""

    def __init__(self, url: str, dbname: str, user: str, password: str, timeout: float = 30.0):
        self.dbname = dbname
        self._client = httpx.Client(
            base_url=url.rstrip('/'),
            auth=(user, password),
            timeout=timeout,
            headers={'Accept': 'application/json'},
        )

    def _db_path(self, *parts: str) -> str:
        return '/'.join([quote(self.dbname, safe=''), *parts])

    def _doc_path(self, doc_id: str) -> str:
        return self._db_path(quote(doc_id, safe=''))

    def _request(self, method: str, path: str, **kwargs) -> dict:
        response = self._client.request(method, '/' + path, **kwargs)
        if response.is_error:
            try:
                body = response.json()
            except ValueError:
                body = {}
            error_class = CouchDBNotFound if response.status_code == 404 else CouchDBError
            raise error_class(
                response.status_code,
                body.get('error', ''),
                body.get('reason', response.text),
            )
        return response.json()

    def get(self, doc_id: str) -> dict:
        return self._request('GET', self._doc_path(doc_id))

    def post(self, doc: dict) -> dict:
        """Create a document. Returns CouchDB's {"ok", "id", "rev"} answer."""
        return self._request('POST', self._db_path(), json=doc)

    def put(self, doc_id: str, doc: dict, rev: str | None = None) -> dict:
        params = {'rev': rev} if rev else None
        return self._request('PUT', self._doc_path(doc_id), json=doc, params=params)

    def delete(self, doc_id: str, rev: str) -> dict:
        return self._request('DELETE', self._doc_path(doc_id), params={'rev': rev})

    def view(self, ddoc: str, view: str, **options) -> dict:
        """Query a view. Options (start_key, end_key, include_docs, reduce, skip, limit...)
        are sent as the JSON body, so keys need no extra encoding."""
        return self._request('POST', self._db_path('_design', quote(ddoc, safe=''), '_view', quote(view, safe='')),
                             json=options)

    def find(self, selector: dict, **options) -> dict:
        return self._request('POST', self._db_path('_find'), json={'selector': selector, **options})


@functools.cache
def get_service() -> CouchDB:
    logger.info("Creating CouchDB client for %s/%s", config['COUCHDB'], config['DBNAME'])
    return CouchDB(config['COUCHDB'], config['DBNAME'], config['DBUSER'], config['DBPASS'])


@contextlib.contextmanager
def get_db_connection():
    yield get_service()
