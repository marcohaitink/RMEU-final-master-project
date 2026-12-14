"""Events the action tables leave out, per player-match, from the raw Opta events (added 14 Dec 2026 after the
SofaScore comparison on 21,169 top-five-league player-matches): dispossessed (50), fouls won / committed (4: outcome
1 = won), yellow / red cards (17: q31 yellow, q32 second yellow, q33 red), tackles won / lost (7 by outcome, plus
83 attempted tackle), take-ons won / lost (3), aerial duels won / lost (44), and goals for / against while the
player was on the pitch (substitutions 18 / 19 and red cards; own goals, q28, count for the other team).
counts(key, season) is cached in outputs/rating/duels/<league>_<season>.csv by file times."""
from __future__ import annotations

import glob
import os

import numpy as np
import pandas as pd

from fmptool import leagues, paths
from fmptool.common import io

R = paths.OUTPUTS / 'rating'
OUT = R / 'duels'
COLS = ['disp_n', 'foul_won_n', 'foul_comm_n', 'yellow_n', 'red_n', 'tackle_won_n', 'tackle_lost_n', 'takeon_won_n',
        'takeon_lost_n', 'aerial_won_n', 'aerial_lost_n', 'gf_on', 'ga_on', 'pen_foul_n']


def _qs(qual):
    return {x.get('qualifierId') for x in qual} if qual is not None else set()


def _match(e):
    e = e[e.typeId.notna()].copy()
    e['tm'] = e.timeMin.astype(float) + e.timeSec.astype(float) / 60
    q = e.qualifier.map(_qs)
    end = float(e.tm.max())
    teams = [t for t in e.contestantId.dropna().unique()]
    goals = []
    for i in e.index[e.typeId == 16]:
        t = e.at[i, 'contestantId']
        if 28 in q.at[i] and len(teams) == 2:
            t = teams[0] if t == teams[1] else teams[1]
        goals.append((float(e.at[i, 'tm']), t))
    rows = []
    for (pid, team), g in e[e.playerId.notna()].groupby(['playerId', 'contestantId']):
        T, o, Q = g.typeId.values, g.outcome.values, q.loc[g.index]
        on = g.tm[T == 19].min() if (T == 19).any() else 0.0
        off_ev = g.tm[(T == 18) | ((T == 17) & Q.map(lambda s: bool({32, 33} & s)).values)]
        off = float(off_ev.min()) if len(off_ev) else end
        rows.append(dict(player_id=pid, team_id=team,
                         disp_n=int((T == 50).sum()), foul_won_n=int(((T == 4) & (o == 1)).sum()),
                         foul_comm_n=int(((T == 4) & (o == 0)).sum()),
                         yellow_n=int(((T == 17) & Q.map(lambda s: 31 in s).values).sum()),
                         red_n=int(((T == 17) & Q.map(lambda s: bool({32, 33} & s)).values).sum()),
                         tackle_won_n=int(((T == 7) & (o == 1)).sum()), tackle_lost_n=int(((T == 7) & (o == 0)).sum() + (T == 83).sum()),
                         takeon_won_n=int(((T == 3) & (o == 1)).sum()), takeon_lost_n=int(((T == 3) & (o == 0)).sum()),
                         aerial_won_n=int(((T == 44) & (o == 1)).sum()), aerial_lost_n=int(((T == 44) & (o == 0)).sum()),
                         gf_on=sum(1 for tm, t in goals if t == team and on <= tm <= off),
                         ga_on=sum(1 for tm, t in goals if t != team and on <= tm <= off),
                         # fouls committed in his own box (display only: the penalty's cost is already in the foul's VAEP)
                         pen_foul_n=int(((T == 4) & (o == 0) & (g.x.values <= 17) & (g.y.values >= 21.1) & (g.y.values <= 78.9)).sum())))
    return rows


def counts(key, season):
    out = OUT / f'{key}_{season}.csv'
    files = sorted(glob.glob(os.path.join(leagues.season_dir(key, season), '*.parquet')))
    if out.exists() and files and out.stat().st_mtime >= max(os.path.getmtime(f) for f in files):
        return pd.read_csv(out)
    rows = []
    for f in files:
        e, _ = io._read_one(f)
        mid = e.match_id.iat[0]
        for r in _match(e):
            r['match_id'] = mid
            rows.append(r)
    d = pd.DataFrame(rows, columns=['match_id', 'player_id', 'team_id'] + COLS)
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_csv(out, index=False)
    return d
