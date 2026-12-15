"""Extra counts for the CIES MR74 rebuild, per player-team-season: aerial duels won in the attacking / defending half
(winner's own-team frame, x >= 50 = attack), successful take-ons, tackles that won possession.
Run from the repo root: python scripts/rating_train/roles_compare/cies_extract.py [budget_s]
-> outputs/rating/roles/cies/extra_<league>_<season>.csv (skips existing)."""
import glob, os, sys, time
import pandas as pd
OUT = 'outputs/rating/roles/cies'
t0, budget = time.time(), float(sys.argv[1]) if len(sys.argv) > 1 else 150
for f in sorted(glob.glob('outputs/rating/actions/*/*/actions.csv.gz')):
    league, season = f.split('/')[3], f.split('/')[4]
    out = f'{OUT}/extra_{league}_{season}.csv'
    if os.path.exists(out): continue
    if time.time() - t0 > budget: print('budget reached'); break
    a = pd.read_csv(f, usecols=['type', 'x', 'player_id', 'team_id'])
    a = a[a.type == 'aerial']
    a['att'] = a.x >= 50
    ae = a.groupby(['player_id', 'team_id']).att.agg(aer_won_att='sum', aer_won_all='size')
    ae['aer_won_def'] = ae.aer_won_all - ae.aer_won_att
    d = pd.read_csv(f'outputs/rating/duels/{league}_{season}.csv')
    du = d.groupby(['player_id', 'team_id'])[['takeon_won_n', 'tackle_won_n']].sum()
    x = ae.join(du, how='outer').fillna(0).reset_index()
    x['league'], x['season'] = league, season
    x.to_csv(out, index=False); print(league, season, len(x), f'{time.time() - t0:.0f}s')
