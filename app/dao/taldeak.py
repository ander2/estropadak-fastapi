import textdistance
import logging

from app.config import DEFAULT_LOGGER
from .db_connection import CouchDBNotFound, get_db_connection
from .sailkapenak import get_rank_key

logger = logging.getLogger(DEFAULT_LOGGER)


def get_taldeak(league: str, year: str | None = None, category: str | None = None) -> list[dict]:
    league = league.upper()

    taldeak = []
    with get_db_connection() as database:
        try:
            all_teams = database.get('talde_izenak2')
            if year is not None:
                resume = database.get(get_rank_key(league, year, category))
                for taldea in resume['stats'].keys():
                    try:
                        short = all_teams[taldea.title()].get('acronym')
                    except KeyError:
                        # Not a known name (e.g. a second boat): borrow the closest team's acronym.
                        team_names = [k for k in all_teams if not k.startswith('_')]
                        team = max(team_names,
                                   key=lambda k: textdistance.hamming.similarity(k, taldea.capitalize()),
                                   default=None)
                        acronym = all_teams[team].get('acronym') if team else None
                        short = (acronym or '') + taldea[-2]
                    taldeak.append({
                        "name": taldea,
                        "alt_names": all_teams.get(taldea, {}).get('alt_names', [taldea]),
                        "short": short
                    })
            else:
                league = league.lower()
                resume = database.get(f'taldeak_{league}')
                for taldea in resume['taldeak']:
                    taldeak.append({
                        "name": taldea,
                        "alt_names": all_teams.get(taldea, {}).get('alt_names', [taldea]),
                        "short": all_teams.get(taldea, {}).get('acronym')
                    })
        except CouchDBNotFound as e:
            logger.error(f"Taldeak document for league {league}, year {year} and category {category} not found: {e}")
        return taldeak


def get_talde_izena(taldea: str) -> str:
    talde_izena = ''
    talde_izenak = {}
    with get_db_connection() as database:
        talde_izenak2 = database.get('talde_izenak2')
        for k, v in talde_izenak2.items():
            if k.startswith('_'):
                continue
            for alt_name in v['alt_names']:
                talde_izenak[alt_name.lower()] = k

        talde_izena = talde_izenak.get(taldea.lower())
        if not talde_izena:
            s = 0
            for k in talde_izenak.keys():
                simmilarity = textdistance.hamming.similarity(k, taldea.lower())
                if simmilarity > s:
                    s = simmilarity
                    talde_izena = k
    return talde_izena
