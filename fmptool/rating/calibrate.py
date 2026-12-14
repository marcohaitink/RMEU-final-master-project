"""Player rating, step 4b: calibration and ratings (pure pandas/numpy + statistics.NormalDist).

Match value    = base (+ xG share, xA share, clearance danger, - dribbled past, + duel / discipline events, + goals conceded on the pitch: with_xg_share) - errors (ERR_XG_W x xG + ERR_GOAL_W x (1 - xG)) + AST_W * ast_goal + fin_goals + MISS_W * fin_misses + ss_saves + CONC_W * ss_conceded   (aggregate.py columns)
                 Positive outcomes (goals, saves) count in full, negative ones (misses, goals conceded) at MISS_W /
                 CONC_W (0.5): a match rating describes the match, but a miss or a conceded goal is mostly chance
                 quality (already in shot creation / the defence) - the SofaScore check (11 Dec) pointed the same way.
Match rating   = z = normal score of the match value within the role group vs a fixed reference (player-matches
                 >= 10 min, 2021/22-2024/25, clean matches); rating = CENTER + SD_LO * z (z < 0), SD_HI * z (0..TAIL_Z),
                 steeper TAIL_SD beyond TAIL_Z; clipped 3-10. Parameters quantile-matched to SofaScore's ratings of 66
                 Serie A 2026/27 starters (short tail below average, heavy tail above, as on SofaScore).
Season value   = per 90, shrunk: role mean + (base_90 - mean) * n/(n + k_role)   [n = minutes, k from split-half]
                 + finishing_np_90 * s/(s + K_FIN)                                 [s = non-penalty shots]
                 + (keepers) shot_stopping_np_90 * f/(f + KEEPER_SHOTS_K)          [f = non-penalty shots faced]
                 Keepers: claims / pick-ups etc. = (mean value + excess over expected) x average count (gk_adjust).
Season rating  = SEASON_MEAN + SEASON_SD * z of the shrunk value vs a fixed reference (>= 900 min, 2021/22-2024/25).
pct_role       = rank within the role among the same league-season's regulars (pct_role_n = pool size): >= 900 min
                 for a full season, scaled to the matches played so far (pool_min, at least 270);
                 pct_role_all pools the 8 leagues (not shown on the site until the league adjustment exists).
                 Rating and percentile are monotone in the shrunk value: same order.
"""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from fmptool.rating.aggregate import CATS

MISS_W, CONC_W = 0.5, 0.5
XG_SHARE = 0.5     # the shooter's share of his chances (non-penalty xG); the pass that made the chance keeps its VAEP
XA_SHARE = 0.5     # the assister's share of the chance he set up (xG of the shot), mirroring XG_SHARE
DP_W = 1.0         # dribbled past (Opta 45): the beaten player is charged the value of the take-on (errors.py)
ERR_XG_W = 0.5     # error (Opta 51): charged ERR_XG_W x xG of the shot it led to ...
ERR_GOAL_W = 0.25  # ... plus ERR_GOAL_W x (1 - xG) when that shot was a goal (tuned on the 665 SofaScore pairs, 14 Dec)
# Events the action tables leave out (duels.py, raw Opta events), goals added per event; fitted together with the
# scale above on the SofaScore 2026/27 top-five training matches (491 matches, 14,809 player-matches); held-out 210
# matches: r 0.714 -> 0.834, MAE 0.383 -> 0.253 (version B, Marco 14 Dec: "as close to SofaScore as possible").
# Counted in dribbling / defending and in the season value too (season y2y 0.451 -> 0.482).
EVENT_W = {'disp_n': -0.0607, 'foul_won_n': 0.1044, 'takeon_won_n': 0.1236, 'takeon_lost_n': -0.0405,          # dribbling
           'foul_comm_n': -0.0691, 'yellow_n': -0.0453, 'red_n': -0.9154, 'tackle_won_n': 0.1135,             # defending
           'tackle_lost_n': 0.0219, 'aerial_won_n': 0.078, 'aerial_lost_n': -0.0542}
DRIB_EVENTS = ['disp_n', 'foul_won_n', 'takeon_won_n', 'takeon_lost_n']
# goals the team conceded while the player was on the pitch (team-defence term, like SofaScore's), per goal
GA_W = {'CB': -0.221, 'FB': -0.221, 'DM': -0.221, 'GK': -0.1638}
GA_W_OTHER = -0.0726
AST_W = 0.5        # match rating only: the assister's share of a goal's outcome (1 - xG)
CLR_W = 1.0        # clearances: credit = CLR_W x P(concede) just before (danger faced); set from the SofaScore pairs
CENTER, SD_LO, SD_HI = 6.755, 0.357, 0.660  # fitted to SofaScore (rating_original) on 14,809 top-five player-matches (14 Dec)
TAIL_Z, TAIL_SD = 2.0, 1.353                 # heavier top tail: 95th pct ~8.6, a 10 at z ~3.4 (~1 in 3,000)
SEASON_MEAN, SEASON_SD = 6.8, 0.40
MIN_MATCH_MIN = 10
REF_SEASONS = ['2021-2022', '2022-2023', '2023-2024', '2024-2025']
SEASON_REF_MIN = 900
RANK_MIN = 270
KEEPER_SHOTS_K = 485
LEVELS = np.r_[1e-4, 2.5e-4, 5e-4, 1e-3, np.linspace(0.002, 0.998, 499), 0.999, 0.9995, 0.99975, 0.9999]
P_CLIP = 5e-5
_inv = np.vectorize(NormalDist().inv_cdf, otypes=[float])


def _z(p):
    return _inv(np.clip(np.asarray(p, float), P_CLIP, 1 - P_CLIP))


def _cdf(values, q):
    return np.interp(np.asarray(values, float), q, LEVELS, left=P_CLIP, right=1 - P_CLIP)


def to_scale(z, center, sd_lo, sd_hi, tail_z=None, tail_sd=None):
    z = np.asarray(z, float)
    r = center + np.where(z < 0, sd_lo, sd_hi) * z
    if tail_z is not None:
        r = np.where(z > tail_z, center + sd_hi * tail_z + tail_sd * (z - tail_z), r)
    return np.clip(r, 3, 10)


def with_xg_share(pm):
    """Additions to the VAEP base: the shooter gets XG_SHARE of his non-penalty xG (VAEP has no credit for getting
    on the end of chances), the assister XA_SHARE of the xG he set up, and clearances CLR_W x the danger faced (VAEP
    values a routine clearance ~0; the SofaScore check showed centre-backs 0.24 lower than SofaScore)."""
    pm = pm.copy()
    add_sh = XG_SHARE * pm.npxg
    add_pa = XA_SHARE * pm.xa if 'xa' in pm else 0.0
    add_df = CLR_W * pm.clr_danger if 'clr_danger' in pm else 0.0
    # errors and being dribbled past (errors.player_terms, attached by scripts/rating_ratings.py): charged in defending
    # being dribbled past (errors.player_terms, attached by scripts/rating_ratings.py): charged in defending, match and
    # season value alike; errors are an outcome term like misses / goals conceded: match rating only (match_value)
    dp = DP_W * pm.dp_val.fillna(0) if 'dp_val' in pm else 0.0
    pm['dp_cost'] = dp
    # raw-event duels / discipline (duels.counts, attached by scripts/rating_ratings.py) and goals conceded on the pitch
    ev_dr = ev_df = ga = 0.0
    if 'disp_n' in pm:
        ev_dr = sum(EVENT_W[k] * pm[k].fillna(0) for k in DRIB_EVENTS)
        ev_df = sum(w * pm[k].fillna(0) for k, w in EVENT_W.items() if k not in DRIB_EVENTS)
        ga = pm.ga_on.fillna(0) * pm.role_group.map(GA_W).fillna(GA_W_OTHER)
    pm['ev_dribbling'], pm['ev_defending'], pm['ga_cost'] = ev_dr, ev_df, ga
    pm['shooting'] = pm.shooting + add_sh
    pm['passing'] = pm.passing + add_pa
    pm['dribbling'] = pm.dribbling + ev_dr
    pm['defending'] = pm.defending + add_df - dp + ev_df
    pm['base'] = pm.base + add_sh + add_pa + add_df - dp + ev_dr + ev_df + ga
    return pm


def match_value(pm):
    """Match value and the two outcome-weighted display categories."""
    shooting_m = pm.shooting + pm.fin_goals + MISS_W * pm.fin_misses
    goalkeeping_m = pm.goalkeeping + pm.ss_saves + CONC_W * pm.ss_conceded
    assist_m = AST_W * pm.ast_goal if 'ast_goal' in pm else 0.0
    err_m = (ERR_XG_W * pm.err_xg.fillna(0) + ERR_GOAL_W * pm.err_goal_term.fillna(0)) if 'err_xg' in pm else 0.0
    total = pm.base - pm.shooting - pm.goalkeeping + shooting_m + goalkeeping_m + assist_m - err_m
    return total, shooting_m, goalkeeping_m


# ---------------- reliability ----------------
def _halves(pm, keys=('league', 'season', 'player_id')):
    d = pm.sort_values(list(keys) + ['match_id']).copy()
    d['half'] = d.groupby(list(keys)).cumcount() % 2
    return d


def split_half_k(pm, value='base', min_half=450):
    """Per role group: split-half (odd / even matches of each player-season) r of per-90 value -> k = minutes at
    which reliability is 0.5 (Spearman-Brown: rel(n) = n / (n + k))."""
    d = _halves(pm[pm.minutes > 0])
    keys = ['league', 'season', 'player_id']
    main = d.groupby(keys + ['role_group']).minutes.sum().reset_index().sort_values('minutes')
    main = main.groupby(keys).tail(1).set_index(keys).role_group
    g = d.groupby(keys + ['half']).agg(m=('minutes', 'sum'), v=(value, 'sum')).unstack('half')
    g = g[(g['m'][0] >= min_half) & (g['m'][1] >= min_half)]
    g['role'] = main.reindex(g.index).values
    out = {}
    for r, x in g.groupby('role'):
        a, b = x['v'][0] / x['m'][0] * 90, x['v'][1] / x['m'][1] * 90
        rho = float(np.corrcoef(a, b)[0, 1]); mh = float(((x['m'][0] + x['m'][1]) / 2).median())
        out[r] = dict(r_half=rho, n=int(len(x)), half_minutes=mh, k=mh * (1 - rho) / rho if rho > 0 else 1e9)
    return out


def finishing_k(pm, min_half_shots=15):
    """Split-half r of finishing per non-penalty shot (goals - xG) -> shots at which reliability is 0.5."""
    d = _halves(pm[pm.shots_np > 0])
    g = d.groupby(['league', 'season', 'player_id', 'half']).agg(s=('shots_np', 'sum'), f=('fin_np', 'sum')).unstack('half')
    g = g[(g['s'][0] >= min_half_shots) & (g['s'][1] >= min_half_shots)]
    rho = float(np.corrcoef(g['f'][0] / g['s'][0], g['f'][1] / g['s'][1])[0, 1])
    sh = float(((g['s'][0] + g['s'][1]) / 2).median())
    return dict(r_half=rho, n=int(len(g)), half_shots=sh, k=sh * (1 - rho) / rho if rho > 0 else 1e6)


# ---------------- season table ----------------
def season_table(pm):
    keys = ['league', 'season', 'player_id']
    sums = ['minutes', 'base', 'gk_n', 'gk_resid'] + CATS + ['fin_goals', 'fin_misses', 'fin_np', 'shots', 'shots_np', 'xg', 'goals',
                                         'ss_saves', 'ss_conceded', 'shot_stopping_np', 'shots_faced_np']
    agg = pm.groupby(keys).agg(player=('player', 'last'), matches=('match_id', 'nunique'), starts=('starter', 'sum'),
                               **{c: (c, 'sum') for c in sums})
    agg['team'] = pm.groupby(keys).team.agg(lambda t: ' / '.join(pd.unique(t)))     # moved mid-season: both clubs
    rm = pm.groupby(keys + ['role_group']).minutes.sum().reset_index().sort_values('minutes')
    last = rm.groupby(keys).tail(1).set_index(keys)
    agg['role'] = last.role_group; agg['role_share'] = last.minutes / agg.minutes
    m = agg.minutes.where(agg.minutes > 0)
    for c in ['base'] + CATS:
        agg[c + '_90'] = agg[c] / m * 90
    agg['finishing_90'] = agg.fin_np / m * 90
    agg['shot_stopping_90'] = agg.shot_stopping_np / m * 90
    return agg.reset_index()


def gk_adjust(st, rate, mean_value):
    """Keepers, season only: the VAEP of claims / pick-ups / punches / smothers / sweeper actions grows with the team's
    workload twice - more actions, and more dangerous moments (a pick-up is worth 0.002 in the calmest decile, 0.053
    in the most dangerous). Replace it by (league mean value per action + the keeper's mean excess over the expected
    value for that action type and danger, models/gk_expected.json) x the average number of such actions per 90."""
    st = st.copy()
    g = st.role.eq('GK') & (st.gk_n > 0)
    adj = (mean_value + st.gk_resid / st.gk_n.where(st.gk_n > 0)) * rate
    st.loc[g, 'base_90'] = st.base_90[g] - st.goalkeeping_90[g] + adj[g]
    st.loc[g, 'goalkeeping_90'] = adj[g]
    return st


def shrink(st, cal):
    st = gk_adjust(st, cal['gk_actions_per_90'], cal['gk_mean_value'])
    k = st.role.map({r: c['k'] for r, c in cal['roles'].items()}).astype(float)
    mu = st.role.map({r: c['mean_90'] for r, c in cal['roles'].items()}).astype(float)
    st['reliability'] = st.minutes / (st.minutes + k)
    st['fin_weight'] = st.shots_np / (st.shots_np + cal['finishing']['k'])
    st['ss_weight'] = np.where(st.role.eq('GK'), st.shots_faced_np / (st.shots_faced_np + KEEPER_SHOTS_K), 0.0)
    st['value_90'] = (mu + (st.base_90 - mu) * st.reliability + st.finishing_90.fillna(0) * st.fin_weight
                      + st.shot_stopping_90.fillna(0) * st.ss_weight)
    return st


# ---------------- fitting ----------------
def fit(pm):
    pm = with_xg_share(pm); pm['total'], _, _ = match_value(pm)
    ref = pm[pm.season.isin(REF_SEASONS) & pm.pass_end_ok & (pm.minutes >= MIN_MATCH_MIN) & pm.role_group.notna()]
    rel_pool = pm[pm.season.isin(REF_SEASONS + ['2025-2026'])]
    rel = split_half_k(rel_pool); fin = finishing_k(rel_pool)
    st = season_table(pm[pm.season.isin(REF_SEASONS)])
    gk = st[(st.role == 'GK') & (st.minutes >= SEASON_REF_MIN)]
    gk_rate = float(gk.gk_n.sum() / gk.minutes.sum() * 90)
    gk_mean = float(gk.goalkeeping.sum() / gk.gk_n.sum())
    st = gk_adjust(st, gk_rate, gk_mean)
    roles = {}
    for r, x in ref.groupby('role_group'):
        big = st[(st.role == r) & (st.minutes >= SEASON_REF_MIN)]
        roles[r] = dict(match_q=np.quantile(x.total, LEVELS).tolist(), n_match=int(len(x)),
                        mean_90=float(np.average(big.base_90, weights=big.minutes)), **rel[r])
    cal = dict(levels=LEVELS.tolist(), roles=roles, finishing=fin, gk_actions_per_90=gk_rate, gk_mean_value=gk_mean,
               params=dict(MISS_W=MISS_W, CONC_W=CONC_W, XG_SHARE=XG_SHARE, XA_SHARE=XA_SHARE, AST_W=AST_W,
                           CLR_W=CLR_W, DP_W=DP_W, EVENT_W=EVENT_W, GA_W=GA_W, GA_W_OTHER=GA_W_OTHER, ERR_XG_W=ERR_XG_W, ERR_GOAL_W=ERR_GOAL_W, CENTER=CENTER, SD_LO=SD_LO, SD_HI=SD_HI, TAIL_Z=TAIL_Z,
                           TAIL_SD=TAIL_SD,
                           SEASON_MEAN=SEASON_MEAN, SEASON_SD=SEASON_SD, MIN_MATCH_MIN=MIN_MATCH_MIN,
                           REF_SEASONS=REF_SEASONS, SEASON_REF_MIN=SEASON_REF_MIN, KEEPER_SHOTS_K=KEEPER_SHOTS_K))
    sst = shrink(season_table(pm[pm.season.isin(REF_SEASONS)]), cal)
    for r in roles:
        big = sst[(sst.role == r) & (sst.minutes >= SEASON_REF_MIN)]
        roles[r]['season_q'] = np.quantile(big.value_90, LEVELS).tolist(); roles[r]['n_season'] = int(len(big))
    return cal


# ---------------- applying ----------------
def match_ratings(pm, cal):
    pm = with_xg_share(pm)
    pm['total'], pm['shooting_m'], pm['goalkeeping_m'] = match_value(pm)
    p = cal['params']
    pm['rating'] = np.nan; pm['match_pct'] = np.nan; pm['z'] = np.nan
    ok = (pm.minutes >= MIN_MATCH_MIN) & pm.role_group.isin(list(cal['roles']))
    for r, idx in pm[ok].groupby('role_group').groups.items():
        pr = _cdf(pm.loc[idx, 'total'], np.asarray(cal['roles'][r]['match_q']))
        pm.loc[idx, 'match_pct'] = pr; pm.loc[idx, 'z'] = _z(pr)
    pm['rating'] = np.where(pm.z.notna(), to_scale(pm.z.fillna(0), p['CENTER'], p['SD_LO'], p['SD_HI'],
                                                    p.get('TAIL_Z'), p.get('TAIL_SD')), np.nan)
    pm['rating'] = pm.rating.round(1)
    return pm


def season_ratings(pm, cal):
    st = shrink(season_table(with_xg_share(pm)), cal)
    st['season_rating'] = np.nan; st['pct_role'] = np.nan; st['pct_role_all'] = np.nan; st['ref_pct'] = np.nan
    # pool for percentiles: players with >= 900 min in a full season, scaled to the season so far (never < RANK_MIN)
    played = st.groupby(['league', 'season']).matches.transform('max')
    st['pool_min'] = np.clip(SEASON_REF_MIN * played / 34, RANK_MIN, SEASON_REF_MIN)
    for r in cal['roles']:
        i = st.role == r
        pr = _cdf(st.loc[i, 'value_90'], np.asarray(cal['roles'][r]['season_q']))
        st.loc[i, 'ref_pct'] = pr
        st.loc[i, 'season_rating'] = np.clip(SEASON_MEAN + SEASON_SD * _z(pr), 3, 10)
        for col, keys in (('pct_role', ['league', 'season']), ('pct_role_all', ['season'])):
            for _, j in st[i].groupby(keys).groups.items():
                pool = np.sort(st.loc[j][st.loc[j].minutes >= st.loc[j, 'pool_min']].value_90.values)
                if len(pool):
                    st.loc[j, col] = np.searchsorted(pool, st.loc[j, 'value_90'].values, side='right') / len(pool)
                    st.loc[j, col + '_n'] = len(pool)
    mr = match_ratings(pm, cal)
    w = mr[mr.rating.notna()]
    avg = w.assign(rw=w.rating * w.minutes).groupby(['league', 'season', 'player_id']).agg(rw=('rw', 'sum'),
                                                                                           m=('minutes', 'sum'))
    st = st.merge((avg.rw / avg.m).rename('avg_match_rating').reset_index(), on=['league', 'season', 'player_id'],
                  how='left')
    st['season_rating'] = st.season_rating.round(2); st['rankable'] = st.minutes >= RANK_MIN
    return st
