from .db_connection import get_db_connection


def get_years_from_db():
    with get_db_connection() as database:
        years = database.get('years')
        return years


def update_years_into_db(years, league):
    with get_db_connection() as database:
        doc = database.get('years')
        if league:
            doc[league] = years
        else:
            doc = years
        database.put('years', doc, rev=doc["_rev"])


def get_active_year():
    with get_db_connection() as database:
        doc = database.get('active_year')
        return doc['year']
