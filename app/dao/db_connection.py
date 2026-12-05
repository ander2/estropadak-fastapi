import contextlib
import functools
import logging

from ibmcloudant.cloudant_v1 import CloudantV1
from ibm_cloud_sdk_core.authenticators import BasicAuthenticator

from app.config import config, DEFAULT_LOGGER

logger = logging.getLogger(DEFAULT_LOGGER)


@functools.cache
def get_service() -> CloudantV1:
    logger.info("Creating CouchDB client for %s", config['COUCHDB'])
    authenticator = BasicAuthenticator(config['DBUSER'], config['DBPASS'])
    service = CloudantV1(authenticator=authenticator)
    service.set_service_url(config['COUCHDB'])
    return service


@contextlib.contextmanager
def get_db_connection():
    yield get_service()
