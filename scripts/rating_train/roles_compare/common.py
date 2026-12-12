import pandas as pd, numpy as np, glob
EPS = 0.05
def load(ref=True):
    d = pd.concat([pd.read_csv(f) for f in glob.glob('features/*.csv.gz')], ignore_index=True)
    if ref: d = d[d.season != '2026-2027']
    return d.reset_index(drop=True)
def per90(d, cols):
    return d[cols].div(d.minutes, axis=0) * 90
def team_rel(d, cols, tmin=900):
    """log ratio of the player's per-90 to the team average (outfielders >= tmin), per team-season."""
    p = per90(d, cols)
    pool = p[d.minutes >= tmin].assign(team_id=d.team_id, season=d.season)
    tm = pool.groupby(['team_id', 'season'])[cols].mean()
    t = tm.reindex(pd.MultiIndex.from_frame(d[['team_id', 'season']])).values
    return np.log((p.values + EPS) / (t + EPS))
def zgroup(d, s, mask):
    """z within league-season, using the rows in mask as the reference."""
    s = pd.Series(np.asarray(s, float), index=d.index)
    g = d.groupby(['league', 'season'])
    mu = s.where(mask).groupby([d.league, d.season]).transform('mean'); sd = s.where(mask).groupby([d.league, d.season]).transform('std')
    return (s - mu) / sd
def gridsum(d, prefix, xs, ys):
    return d[[f'{prefix}{i}_{j}' for i in xs for j in ys]].sum(axis=1)
def nxt(x, cols):
    x = x.copy(); x['s0'] = x.season.str[:4].astype(int)
    return x.merge(x.assign(s0=x.s0 - 1)[['player_id', 's0'] + cols], on=['player_id', 's0'], suffixes=('', '_n'))
def team_share(x, c):
    return x.groupby(['team_id', 'season'])[c].transform('mean').var() / x[c].var()
