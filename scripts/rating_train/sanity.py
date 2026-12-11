"""Sanity checks on VAEP values: value by action type; 2025/26 per-90 leaders by role group; Inter players."""
import glob, sys
import numpy as np, pandas as pd
pd.set_option('display.width', 220); pd.set_option('display.max_columns', 30)
SRC = '/mnt/user-data/uploads/FMP/outputs/rating/actions'; VAL = '/home/claude/rating/values'
SEASON = sys.argv[1] if len(sys.argv) > 1 else '2025-2026'
CATEGORY = {**{t: 'shooting' for t in ['shot', 'shot_freekick', 'shot_penalty']},
            **{t: 'passing' for t in ['pass', 'cross', 'throw_in', 'freekick_short', 'freekick_crossed', 'corner_short',
                                      'corner_crossed', 'goalkick']},
            **{t: 'dribbling' for t in ['carry', 'take_on', 'bad_touch']},
            **{t: 'defending' for t in ['tackle', 'interception', 'recovery', 'clearance', 'shot_block', 'pass_block', 'foul']},
            **{t: 'goalkeeping' for t in ['keeper_save', 'keeper_claim', 'keeper_punch', 'keeper_pick_up', 'keeper_smother',
                                          'keeper_sweeper']}}
A, S = [], []
for f in sorted(glob.glob(f'{SRC}/*/{SEASON}/actions.csv.gz')):
    lg = f.split('/')[-3]
    a = pd.read_csv(f, usecols=['match_id', 'action_id', 'team', 'player_id', 'player', 'role_group', 'type', 'result'])
    v = pd.read_csv(f'{VAL}/{lg}/{SEASON}/values.csv.gz')
    a = a.merge(v, on=['match_id', 'action_id']); a['league'] = lg; A.append(a)
    s = pd.read_csv(f.replace('actions.csv.gz', 'segments.csv.gz')); s['league'] = lg; S.append(s)
A = pd.concat(A, ignore_index=True); S = pd.concat(S, ignore_index=True)
A['category'] = A.type.map(CATEGORY)
n_m = A.match_id.nunique()
by_type = A.groupby('type').agg(n_pm=('vaep', lambda x: len(x) / n_m), mean=('vaep', 'mean'), off=('offensive', 'mean'),
                                 dfn=('defensive', 'mean'), total_pm=('vaep', lambda x: x.sum() / n_m))
print(f'== {SEASON}: value by action type (per match = both teams) ==')
print(by_type.sort_values('total_pm', ascending=False).round(4).to_string())
# players: minutes from segments, main role group = most minutes
mins = S.groupby(['league', 'playerId', 'role_group']).sec.sum().reset_index()
tot = mins.groupby(['league', 'playerId']).sec.sum()
main = mins.sort_values('sec').groupby(['league', 'playerId']).tail(1).set_index(['league', 'playerId']).role_group
P = A.groupby(['league', 'player_id']).agg(player=('player', 'last'), team=('team', 'last'), vaep=('vaep', 'sum'),
                                           off=('offensive', 'sum'), dfn=('defensive', 'sum'))
cat = A.pivot_table(index=['league', 'player_id'], columns='category', values='vaep', aggfunc='sum').fillna(0)
P = P.join(cat)
P.index.names = ['league', 'playerId']
P['minutes'] = tot.reindex(P.index).values / 60; P['role'] = main.reindex(P.index).values
P = P[P.minutes >= 900]
for c in ['vaep', 'off', 'dfn', 'shooting', 'passing', 'dribbling', 'defending', 'goalkeeping']:
    P[c + '90'] = P[c] / P.minutes * 90
print('\n== per-90 VAEP by role group (>= 900 min): median, p90, n ==')
print(P.groupby('role').vaep90.describe(percentiles=[.5, .9])[['count', '50%', '90%']].round(3).to_string())
cols = ['player', 'team', 'league', 'minutes', 'vaep90', 'shooting90', 'passing90', 'dribbling90', 'defending90', 'goalkeeping90']
for r in ['GK', 'CB', 'FB', 'DM', 'CM', 'AM', 'W', 'ST']:
    print(f'\n-- top 8 {r} --')
    print(P[P.role == r].sort_values('vaep90', ascending=False).reset_index()[cols].head(8).round(3).to_string(index=False))
print('\n-- Inter (>= 900 min) --')
print(P[P.team == 'Internazionale'].sort_values('vaep90', ascending=False).reset_index()[['role'] + cols].round(3).to_string(index=False))
P.reset_index().to_csv(f'/home/claude/rating/players_{SEASON}.csv', index=False)
