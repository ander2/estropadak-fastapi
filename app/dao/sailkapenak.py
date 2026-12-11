import logging

from app.common.errors import NotFoundError

from .db_connection import CouchDBNotFound, get_db_connection
from app.config import DEFAULT_LOGGER


logger = logging.getLogger(DEFAULT_LOGGER)

CATEGORISED_LEAGUES = ('GBL', 'BBL', 'BTL', 'GTL')


def get_rank_key(league: str, year: int, category: str | None) -> str:
    """Id of a league's yearly rank document; categorised leagues have one per category."""
    league = league.upper()
    if league in CATEGORISED_LEAGUES and category:
        return 'rank_{}_{}_{}'.format(league, year, category.replace(' ', '_').lower())
    return 'rank_{}_{}'.format(league, year)


def get_sailkapena_by_league_year(league, year, category) -> dict:
    key = get_rank_key(league, year, category)
    with get_db_connection() as database:
        try:
            doc = database.get(key)
        except CouchDBNotFound:
            raise NotFoundError(f"Sailkapena {key} not found")
        result = {
            'total': 1,
            'docs': [doc]
        }
        return result


def get_sailkapena_by_league(league):
    league = league.upper()
    key = 'rank_{}'.format(league)
    endkey = "{}z".format(key)

    start = key
    end = endkey
    with get_db_connection() as database:
        try:
            result = []
            ranks = database.view(
                "estropadak",
                "rank",
                start_key=start,
                end_key=end,
                reduce=True,
            )
            count = ranks.get('rows', [{'value': 0}])[0]['value']
            if count > 0:
                ranks = database.view(
                    "estropadak",
                    "rank",
                    start_key=start,
                    end_key=end,
                    include_docs=True,
                    reduce=False,
                )
                for rank in ranks['rows']:
                    result.append(rank['doc'])
        except KeyError:
            return {'error': 'Estropadak not found'}, 404
        return {
            'total': count,
            'docs': result
        }


def get_sailkapena_by_id(id: str) -> dict:
    with get_db_connection() as database:
        try:
            doc = database.get(id)
            return doc
        except CouchDBNotFound:
            raise NotFoundError(f"Sailkapena {id} not found")


def get_sailkapenak_by_teams(league: str, year: int, teams: list[str]) -> dict:
    with get_db_connection() as database:
        try:
            doc_count = 0
            result = []
            for team in teams:
                key = [team, league]
                end_key= [team, league]
                if year:
                    key.append(year)
                    end_key = [team, league, year]
                else:
                    end_key = [team, key[1] + '_']
                logger.debug(f'>>{key} {end_key}')
                sailkapenak_count = database.view(
                    "sailkapenak",
                    "by_team",
                    start_key=key,
                    end_key=end_key,
                    include_docs=False,
                    reduce=True,
                )
                if len(sailkapenak_count['rows']) > 0:
                    doc_count = doc_count + sailkapenak_count.get('rows', [{'value': 0}])[0]['value']
                    sailkapenak = database.view(
                        "sailkapenak",
                        "by_team",
                        start_key=key,
                        end_key=end_key,
                        include_docs=False,
                        reduce=False,
                    )
                    for emaitza in sailkapenak['rows']:
                        parts = emaitza['id'].split('_')
                        doc = database.get(emaitza['id'])
                        doc_ = {}
                        for name, stat in doc['stats'].items():
                            if name == team:
                                stat_ = {
                                    "name": team,
                                    "value": stat
                                }
                                league_ = parts[1]
                                year_ = parts[2]
                                doc_['year'] = year_
                                doc_['league'] = league_
                                doc_['stats'] = [stat_]
                                break
                        if len(result) == 0:
                            result.append(doc_)
                        found = False
                        for res in result:
                            if res['year'] == year_:
                                res['stats'].append(stat_)
                                found = True
                        if not found:
                            result.append(doc_)
            logger.debug(result)
            return {
                'total': len(result),
                'docs': result
            }
        except KeyError:
            raise NotFoundError(f"Sailkapena for {teams} not found")


def insert_sailkapena_into_db(sailkapena):
    with get_db_connection() as database:
        doc = database.post(sailkapena)
        return doc


def update_sailkapena_into_db(sailkapena_id, sailkapena):
    with get_db_connection() as database:
        doc = database.get(sailkapena_id)
        doc["stats"] = sailkapena["stats"]
        database.put(sailkapena_id, doc, rev=doc["_rev"])
        return doc


def delete_sailkapena_from_db(sailkapena_id):
    with get_db_connection() as database:
        try:
            doc = database.get(sailkapena_id)
            database.delete(sailkapena_id, rev=doc["_rev"])
        except CouchDBNotFound:
            logger.info(f"Sailkapenak document with id {sailkapena_id} not found")
