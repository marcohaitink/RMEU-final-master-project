"""Goal contributions per player-team-season from Opta's own tags (raw events), for the club page's G+A card:
goals = type 16 without own-goal qualifier 28 (penalties included, as in official tables); assists = events with
Opta's `assist` flag (1 = assist). Cached in outputs/rating/contrib/<league>_<season>.csv by file times."""
from __future__ import annotations

import glob
import os

import pandas as pd

from fmptool import leagues, paths
from fmptool.common import io

R = paths.OUTPUTS / 'rating' / 'contrib'


def _quals(q):
    return {x.get('qualifierId') for x in q} if isinstance(q, (list, tuple)) or hasattr(q, '__iter__') and not isinstance(q, str) else set()


def contributions(key, season):
    out = R / f'{key}_{season}.csv'
    files = sorted(glob.glob(os.path.join(leagues.season_dir(key, season), '*.parquet')))
    if out.exists() and files and out.stat().st_mtime >= max(os.path.getmtime(f) for f in files):
        return pd.read_csv(out)
    rows = []
    for f in files:
        e, _ = io._read_one(f)
        g = e[e.typeId == 16]
        for r in g.itertuples():
            q = r.qualifier if r.qualifier is not None else []
            own = 28 in _quals(q)
            pen = 9 in _quals(q)
            rows.append(dict(match_id=r.match_id, player_id=r.playerId, player=r.playerName, team_id=r.contestantId,
                             kind='own_goal' if own else 'goal', penalty=int(pen)))
        a = e[pd.to_numeric(e['assist'], errors='coerce') == 1]
        for r in a.itertuples():
            rows.append(dict(match_id=r.match_id, player_id=r.playerId, player=r.playerName, team_id=r.contestantId,
                             kind='assist', penalty=0))
    d = pd.DataFrame(rows, columns=['match_id', 'player_id', 'player', 'team_id', 'kind', 'penalty'])
    t = (d[d.kind != 'own_goal'].groupby(['player_id', 'team_id'])
         .agg(player=('player', 'last'), goals=('kind', lambda k: (k == 'goal').sum()),
              assists=('kind', lambda k: (k == 'assist').sum()),
              pen_goals=('penalty', 'sum')).reset_index())
    R.mkdir(parents=True, exist_ok=True)
    t.to_csv(out, index=False)
    return t
