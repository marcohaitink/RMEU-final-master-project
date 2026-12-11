import sys, glob, json, os, time, unicodedata
sys.path.insert(0, '/home/claude/rating/pkg')
import numpy as np, pandas as pd
from fmptool.rating import aggregate as ag, psxg as px, vaep, calibrate as cb
pd.set_option('display.width', 230)
t0 = time.time(); SRC = '/mnt/user-data/uploads/FMP/outputs/rating'
M = dict(np.load('models/psxg.npz', allow_pickle=True))
duel = json.load(open('models/duel_values.json')); gkt = json.load(open('models/gk_expected.json')); pen = json.load(open('models/priors.json'))['penalty_prior']
q = pd.read_csv(f'{SRC}/match_quality.csv', usecols=['match_id', 'pass_end_ok']); ok = dict(zip(q.match_id, q.pass_end_ok))
os.makedirs('pm', exist_ok=True)
for f in sorted(glob.glob(f'{SRC}/actions/*/*/actions.csv.gz')):
    lg, s = f.split('/')[-3:-1]; dst = f'pm/{lg}__{s}.csv.gz'
    if os.path.exists(dst): continue
    a = pd.read_csv(f, usecols=['match_id', 'action_id', 'team_id', 'team', 'player_id', 'player', 'type', 'result', 'xg_proxy', 'x', 'y',
                                'duel_loser_id', 'duel_loser', 'duel_loser_team'], low_memory=False)
    v = pd.read_csv(f'values/{lg}/{s}/values.csv.gz'); seg = pd.read_csv(f'{SRC}/actions/{lg}/{s}/segments.csv.gz')
    sh = pd.read_csv(f'shots_data/shots/{lg}/{s}/shots.csv.gz')
    sh['psxg'] = vaep.predict_proba(M, px.features(sh).values); sh['prevented'] = sh.psxg - sh.goal.astype(float)
    pm = ag.player_matches(a, v, seg, sh, ok, penalty_prior=pen, duel_table=duel, gk_table=gkt)
    pm.insert(0, 'season', s); pm.insert(0, 'league', lg); pm.round(5).to_csv(dst, index=False, compression='gzip')
print('player-matches built', round(time.time() - t0), 's', flush=True)
pm = pd.concat([pd.read_csv(f) for f in sorted(glob.glob('pm/*.csv.gz'))], ignore_index=True); pm['pass_end_ok'] = pm.pass_end_ok.astype(bool)
cal = cb.fit(pm); json.dump(cal, open('models/calibration.json', 'w'))
mr = cb.match_ratings(pm, cal); mr.to_csv('match_ratings_all.csv.gz', index=False, compression='gzip')
st = cb.season_ratings(pm, cal); st.to_csv('season_ratings_all.csv.gz', index=False, compression='gzip')
print('finishing k', round(cal['finishing']['k']), '| roles k', {r: round(c['k']) for r, c in cal['roles'].items()})
m = mr[(mr.season == '2025-2026') & mr.rating.notna()]
print(f"2025/26: mean {m.rating.mean():.2f} sd {m.rating.std():.2f} | starters mean {m[m.minutes>=60].rating.mean():.2f} sd {m[m.minutes>=60].rating.std():.2f} | 10s 1 in {len(m)//max(1,int((m.rating>=10).sum()))}")
def key(n):
    n = unicodedata.normalize('NFKD', str(n)).encode('ascii', 'ignore').decode().lower().replace('-', ' '); return n.split()[-1][:5]
mid = {'A': '7yqe6eq5a5knpkp6hi7eypyqc', 'C': '7vz5px77zw7ha4sh9a7h91t04', 'E': '7rzitakki3g6g7m9yj4totn2s'}
sf = pd.read_csv('sofa_manual.csv'); sf['match_id'] = sf.shot.map(mid); sf['k'] = sf.player.map(key)
x = mr[mr.match_id.isin(mid.values())].copy(); x['club'] = x.team.replace({'Internazionale': 'Inter'}); x['k'] = x.player.map(key)
x = sf.merge(x, on=['match_id', 'club', 'k'], suffixes=('_sofa', '')).drop_duplicates(['match_id', 'club', 'shirt']); x['diff'] = x.rating - x.sofa_rating
print(f"SofaScore check: n {len(x)} | r {x.rating.corr(x.sofa_rating):.2f} | mean {x.rating.mean():.2f}/{x.sofa_rating.mean():.2f} sd {x.rating.std():.2f}/{x.sofa_rating.std():.2f} | mean abs diff {x['diff'].abs().mean():.2f}")
print('by role (ours - sofa):', x.groupby('role_group')['diff'].mean().round(2).to_dict())
x.to_csv('sofa_pairs_v3.csv', index=False)
s = st[(st.season == '2025-2026') & (st.minutes >= 1500)]
cols = ['player', 'team', 'minutes', 'value_90', 'season_rating', 'avg_match_rating']
for r in ['ST', 'W', 'AM', 'GK']:
    print(f'-- {r} --'); print(s[s.role == r].sort_values('value_90', ascending=False).head(6)[cols].round(3).to_string(index=False))
i = st[(st.season == '2025-2026') & st.team.str.contains('Internazionale') & (st.minutes >= 900)]
print('-- Inter --'); print(i.sort_values('season_rating', ascending=False)[['player', 'role', 'minutes', 'value_90', 'season_rating', 'avg_match_rating']].round(2).to_string(index=False))
st['y'] = st.season.str[:4].astype(int); yy = st.merge(st.assign(y=st.y - 1), on=['player_id', 'y'], suffixes=('', '_n'))
yy = yy[(yy.minutes >= 1500) & (yy.minutes_n >= 1500) & (yy.role == yy.role_n)]
print('year-to-year r:', round(yy.value_90.corr(yy.value_90_n), 3), {r: round(g.value_90.corr(g.value_90_n), 2) for r, g in yy.groupby('role')})
