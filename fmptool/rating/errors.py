"""Errors and being dribbled past (added 14 Dec 2026; Marco: important for defenders and midfielders).

VAEP values an action by the change in danger right after it, so (1) a mistake that hands the ball over in a calm-
looking spot costs almost nothing even when the opponent scores seconds later (the goal's value goes to the scorer),
and (2) Opta's "challenge" (type 45: dribbled past) is a duel record, not an action, so the beaten player is never
charged. Opta tags errors (type 51; qualifier 169 = led to a shot, 170 = led to a goal).

extract(key, season) reads the raw event files once (cached in outputs/rating/errors/<league>_<season>.csv by file
times):  kind = 'dribbled_past' (ref = the opponent's successful take-on, type 3, within 3 s)  or  'error'
(ref = the first opponent shot, types 13-16, within 20 s; shot / goal flags from Opta's qualifiers).
player_terms(key, season) -> per player-match: dp_n, dp_val (sum of the beating take-ons' VAEP, floored at 0),
err_n, err_shot_n, err_goal_n, err_xg (xG of the shots the errors led to), err_goal_term (sum of 1 - xG for goals).
"""
from __future__ import annotations

import glob
import os

import numpy as np
import pandas as pd

from fmptool import leagues, paths
from fmptool.common import io

R = paths.OUTPUTS / 'rating'
OUT = R / 'errors'
SHOTS = {13, 14, 15, 16}
TERMS = ['dp_n', 'dp_val', 'err_n', 'err_shot_n', 'err_goal_n', 'err_xg', 'err_goal_term']


def _q(qual):
    return {x.get('qualifierId') for x in qual} if qual is not None else set()


def _match_rows(e):
    e = e.sort_values(['periodId', 'timeMin', 'timeSec', 'eventId']).reset_index(drop=True)
    sec = e.periodId * 10000 + e.timeMin * 60 + e.timeSec
    rows = []
    for i in np.flatnonzero(e.typeId.values == 45):
        me = e.contestantId.iat[i]
        w = e[(sec - sec.iat[i]).abs().le(3) & (e.typeId == 3) & (e.outcome == 1) & (e.contestantId != me)]
        ref = int(w.loc[(w.index.to_series() - i).abs().idxmin(), 'id']) if len(w) else None
        rows.append(dict(kind='dribbled_past', player_id=e.playerId.iat[i], team_id=me, event_id=int(e['id'].iat[i]),
                         ref_event_id=ref, led_shot=0, led_goal=0))
    for i in np.flatnonzero(e.typeId.values == 51):
        me = e.contestantId.iat[i]
        q = _q(e.qualifier.iat[i])
        nxt = e.iloc[i + 1:]
        w = nxt[(sec.iloc[i + 1:] - sec.iat[i]).le(20) & nxt.typeId.isin(SHOTS) & (nxt.contestantId != me)]
        ref = int(w['id'].iat[0]) if len(w) else None
        goal = int(170 in q or (len(w) and w.typeId.iat[0] == 16 and 28 not in _q(w.qualifier.iat[0])))
        rows.append(dict(kind='error', player_id=e.playerId.iat[i], team_id=me, event_id=int(e['id'].iat[i]),
                         ref_event_id=ref, led_shot=int(169 in q or 170 in q or ref is not None), led_goal=goal))
    return rows


def extract(key, season):
    out = OUT / f'{key}_{season}.csv'
    files = sorted(glob.glob(os.path.join(leagues.season_dir(key, season), '*.parquet')))
    if out.exists() and files and out.stat().st_mtime >= max(os.path.getmtime(f) for f in files):
        return pd.read_csv(out)
    rows = []
    for f in files:
        e, _ = io._read_one(f)
        for r in _match_rows(e):
            r['match_id'] = e.match_id.iat[0]
            rows.append(r)
    d = pd.DataFrame(rows, columns=['match_id', 'kind', 'player_id', 'team_id', 'event_id', 'ref_event_id', 'led_shot', 'led_goal'])
    OUT.mkdir(parents=True, exist_ok=True)
    d.to_csv(out, index=False)
    return d


def player_terms(key, season):
    """Per player-match error and dribbled-past terms (values from the action and value tables), cached in
    outputs/rating/errors/terms_<league>_<season>.csv (rebuilt when the records, actions or values change)."""
    out = OUT / f'terms_{key}_{season}.csv'
    deps = [OUT / f'{key}_{season}.csv', R / 'actions' / key / season / 'actions.csv.gz', R / 'values' / key / season / 'values.csv.gz']
    if out.exists() and all(p.exists() and p.stat().st_mtime <= out.stat().st_mtime for p in deps):
        return pd.read_csv(out)
    t = _player_terms(key, season)
    t.to_csv(out, index=False)
    return t


def _player_terms(key, season):
    d = extract(key, season)
    cols = ['match_id', 'player_id', 'dp_n', 'dp_val', 'err_n', 'err_shot_n', 'err_goal_n', 'err_xg', 'err_goal_term']
    if not len(d):
        return pd.DataFrame(columns=cols)
    a = pd.read_csv(R / 'actions' / key / season / 'actions.csv.gz', usecols=['match_id', 'action_id', 'event_id', 'type', 'xg_proxy'],
                    low_memory=False)
    v = pd.read_csv(R / 'values' / key / season / 'values.csv.gz', usecols=['match_id', 'action_id', 'vaep'])
    a = a.dropna(subset=['event_id']).merge(v, on=['match_id', 'action_id'], how='left')
    a['event_id'] = a.event_id.astype('int64')
    ev = a.drop_duplicates(['match_id', 'event_id']).set_index(['match_id', 'event_id'])
    d = d.copy()
    ok = d.ref_event_id.notna()
    idx = pd.MultiIndex.from_arrays([d.match_id[ok], d.ref_event_id[ok].astype('int64')])
    d.loc[ok, 'ref_vaep'] = ev.vaep.reindex(idx).values
    d.loc[ok, 'ref_xg'] = ev.xg_proxy.reindex(idx).values
    dp = d[d.kind == 'dribbled_past']
    er = d[d.kind == 'error']
    g1 = dp.assign(v=dp.ref_vaep.fillna(0).clip(lower=0)).groupby(['match_id', 'player_id']).agg(dp_n=('kind', 'size'), dp_val=('v', 'sum'))
    xg = er.ref_xg.fillna(0).where(er.led_shot.astype(bool), 0)
    g2 = er.assign(x=xg, gt=np.where(er.led_goal.astype(bool), 1 - xg.clip(upper=1), 0.0)).groupby(['match_id', 'player_id']).agg(
        err_n=('kind', 'size'), err_shot_n=('led_shot', 'sum'), err_goal_n=('led_goal', 'sum'), err_xg=('x', 'sum'),
        err_goal_term=('gt', 'sum'))
    return g1.join(g2, how='outer').fillna(0).reset_index()[cols]
