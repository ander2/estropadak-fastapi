import os
import logging

config = {
    'COUCHDB': 'http://couchdb:5984',
    'DBNAME': 'estropadak',
    'DBUSER': 'admin',
    'DBPASS': '',
}

if 'COUCHDB' in os.environ:
    config['COUCHDB'] = os.environ['COUCHDB']

if 'DBNAME' in os.environ:
    config['DBNAME'] = os.environ['DBNAME']

if 'DBUSER' in os.environ:
    config['DBUSER'] = os.environ['DBUSER']

if 'DBPASS' in os.environ:
    config['DBPASS'] = os.environ['DBPASS']


JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', '')


def check_required_settings() -> None:
    """Raise if a setting the API cannot run safely without is empty."""
    missing = []
    if not JWT_SECRET_KEY:
        missing.append('JWT_SECRET_KEY')
    if not config['DBPASS']:
        missing.append('DBPASS')
    if missing:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")


MIN_YEAR = 2002
CATEGORIES = ['IG', 'IN', 'PG', 'PN', 'JG', 'JN', 'SG', 'SN']
PAGE_SIZE = 50

DEFAULT_LOGGER = 'estropadak'
LOG_LEVEL = os.environ.get('LOG_LEVEL', logging.INFO)

LOG_FORMAT = '%(levelname)-9s %(asctime)s %(module)s %(filename)-8s %(message)s'
logging.basicConfig(format=LOG_FORMAT, level=LOG_LEVEL)