"""The leagues we cover: one clean key per league, used in folder lookups, store files and site addresses.

The scraper names each league-season folder after the Opta feed ('Primera-Divisi-n_2026-2027_<id>', the accent
dropped), so `folder` is that prefix; `key` is ours ('la-liga'); `name` is what pages show.

    from fmptool import leagues
    leagues.get('la-liga').name                       # 'La Liga'
    leagues.season_dir('la-liga', '2026-2027')        # .../Primera-Divisi-n_2026-2027_<id>
    leagues.latest_season('bundesliga')               # '2026-2027' (newest folder on disk)
    leagues.available()                               # [(league, season), ...] found on disk
    leagues.season_dir('ucl')                         # .../UEFA-Champions-League_2026-2027_<id> (EUROPE)
"""
from dataclasses import dataclass
from pathlib import Path

from fmptool import paths


@dataclass(frozen=True)
class League:
    key: str            # ours: file names, URLs (#la-liga/2026-2027/real-madrid)
    name: str           # shown on pages
    folder: str         # folder prefix written by the scraper (Opta competition name, slugged)
    country: str
    footylogos: str     # league key of the picture site (assets/players/download_portraits.py)


LEAGUES = [
    League('serie-a', 'Serie A', 'Serie-A', 'Italy', 'serie-a'),
    League('premier-league', 'Premier League', 'Premier-League', 'England', 'premier-league'),
    League('la-liga', 'La Liga', 'Primera-Divisi-n', 'Spain', 'laliga'),
    League('bundesliga', 'Bundesliga', 'Bundesliga', 'Germany', 'bundesliga'),
    League('ligue-1', 'Ligue 1', 'Ligue-1', 'France', 'ligue-1'),
    League('primeira-liga', 'Primeira Liga', 'Primeira-Liga', 'Portugal', 'liga-portugal'),
    League('eredivisie', 'Eredivisie', 'Eredivisie', 'Netherlands', 'eredivisie'),
    League('belgian-pro-league', 'Belgian Pro League', 'First-Division-A', 'Belgium', 'belgian-pro-league'),
]
# European club competitions: used for calendars, results and light opponent reports only - league context (metrics,
# ranks, percentiles) stays league-only. Only the clubs of LEAGUES are in scope; other participants appear as opponents.
EUROPE = [
    League('ucl', 'UEFA Champions League', 'UEFA-Champions-League', 'Europe', ''),
    League('uel', 'UEFA Europa League', 'UEFA-Europa-League', 'Europe', ''),
    League('uecl', 'UEFA Conference League', 'UEFA-Conference-League', 'Europe', ''),
]
# Competitions downloaded for ONE club only (B / U23 teams): event collection, not league context - with one club's
# matches there are no league percentiles, ranks or ratings, so nothing here feeds Team Analysis or the ratings yet.
CLUB_ONLY = [
    League('serie-c', 'Serie C', 'Serie-C', 'Italy', ''),
]
CLUB_ONLY_TEAM = {'serie-c': ('9nlk57kpm8hrwvzwaroxmetck', 'Inter U23')}    # Opta team id ('Internazionale II'), name
_ALL = LEAGUES + EUROPE + CLUB_ONLY
_BY = {x.key: x for x in _ALL} | {x.folder.lower(): x for x in _ALL} | {x.name.lower(): x for x in _ALL}


def is_europe(league):
    return get(league) in EUROPE


def only_team(league):
    """(Opta team id, name) when a competition is collected for one club only, else None."""
    return CLUB_ONLY_TEAM.get(get(league).key)


def get(league):
    """League by key, scraper folder prefix or display name (any case): 'la-liga', 'Primera-Divisi-n', 'La Liga'."""
    x = _BY.get(str(league).strip().lower()) or _BY.get(str(league).strip().lower().replace(' ', '-'))
    if x is None:
        raise KeyError(f'unknown league {league!r}; known: {", ".join(x.key for x in _ALL)}')
    return x


def season_key(season):
    """'2026/27', '2026/2027', '2026-27', '2026-2027', 2026 -> '2026-2027'."""
    y = int(str(season)[:4])
    return f'{y}-{y + 1}'


def expected_season(today=None):
    """The season being played on a date, from its start in August: 24 Dec 2026 -> '2026-2027'."""
    import datetime
    d = today or datetime.date.today()
    return season_key(d.year if d.month >= 8 else d.year - 1)


def season_dir(league, season=None):
    """Folder of one league-season inside paths.DATA_ROOT (latest season on disk when season is None)."""
    lg = get(league)
    season = season_key(season) if season else latest_season(lg.key)
    hits = sorted(Path(paths.DATA_ROOT).glob(f'{lg.folder}_{season}_*'))
    if not hits:
        raise FileNotFoundError(f'No {lg.name} {season} folder ({lg.folder}_{season}_*) in {paths.DATA_ROOT}')
    return str(hits[0])


def seasons(league):
    """Seasons of a league on disk, oldest first: ['2021-2022', ..., '2026-2027']."""
    lg = get(league)
    return sorted({p.name[len(lg.folder) + 1:len(lg.folder) + 10] for p in Path(paths.DATA_ROOT).glob(f'{lg.folder}_*')
                   if p.is_dir() and p.name[len(lg.folder) + 1:len(lg.folder) + 10][4:5] == '-'})


def latest_season(league):
    s = seasons(league)
    if not s:
        raise FileNotFoundError(f'No {get(league).name} folders in {paths.DATA_ROOT}')
    return s[-1]


def available(season=None):
    """(league key, season) pairs found on disk; only `season` when given."""
    want = season_key(season) if season else None
    return [(lg.key, s) for lg in LEAGUES for s in seasons(lg.key) if want in (None, s)]


def of_folder(folder):
    """League of a season folder path or name: '.../Primera-Divisi-n_2026-2027_<id>' -> League('la-liga', ...)."""
    name = Path(folder).name
    for lg in sorted(_ALL, key=lambda x: -len(x.folder)):
        if name.startswith(lg.folder + '_'):
            return lg
    raise KeyError(f'no known league for folder {name}')
