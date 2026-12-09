"""Most common XI per formation role and the main substitutes, from line-ups, substitutions and formation changes
(core.slot_segments). Roles are the formation-slot names learnt from the league (core.slot_roles)."""
from __future__ import annotations
import numpy as np, pandas as pd
from fmptool.gamemodel import core as gc

# 3-5-2 in Opta's formation 12, ordered back to front; the XI is filled in this order
ROLES_352 = [
    'goalkeeper',
    'right centre-back',
    'centre-back',
    'left centre-back',
    'right wing-back',
    'left wing-back',
    'right central midfielder',
    'defensive midfielder',
    'left central midfielder',
    'right striker',
    'left striker',
]

# Opta formation ids (line-up event qualifier 130)
FORMATION_NAMES = {
    2: '4-4-2', 3: '4-1-2-1-2', 4: '4-3-3', 5: '4-5-1', 6: '4-4-1-1', 7: '4-1-4-1', 8: '4-2-3-1', 9: '4-3-2-1',
    10: '5-3-2', 11: '5-4-1', 12: '3-5-2', 13: '3-4-3', 14: '3-1-3-1-2', 15: '4-2-2-2', 16: '3-5-1-1', 17: '3-4-2-1',
    18: '3-4-1-2', 19: '3-1-4-2', 20: '3-4-3 (diamond)', 21: '4-1-3-2', 23: '4-3-1-2', 24: '3-2-4-1', 25: '3-3-3-1',
}


def formation_name(fid):
    return FORMATION_NAMES.get(int(fid), f'formation {fid}')


def formation_usage(D, team):
    """Starting formation of every match of `team` -> counts per Opta formation id (int), most used first."""
    s = D['segments']; s = s[(s.team == team) & s.starter].drop_duplicates('match_id')
    return s.formation.astype(int).value_counts()


def _role_key(role):
    """Fill order of the XI: line (goalkeeper, centre-backs, full / wing-backs, midfield, forwards), then right,
    centre, left; in midfield, deeper roles first among centre roles. Wingers and wide forwards count as attacking
    midfielders on their side, so a 4-2-3-1 right winger's minutes go to the right attacking midfielder of a 4-3-2-1
    or 3-4-2-1, not to the striker. Reproduces ROLES_352 for Opta formation 12."""
    r = role.split(' (')[0]
    side = 0 if r.startswith('right') else 2 if r.startswith('left') else 1
    wide_att = side != 1 and any(k in r for k in ('winger', 'forward'))     # wingers / wide forwards = wide
    line = (0 if 'goalkeeper' in r else 1 if 'centre-back' in r else 2 if r.endswith('-back') else       # attacking
            4 if not wide_att and any(k in r for k in ('striker', 'forward')) else 3)                  # midfielders
    depth = 0 if 'defensive' in r else 2 if ('attacking' in r or wide_att) else 1
    return line, side, depth


def nearest_roles(role, roles):
    """The roles of `roles` closest to `role` (line, then side, then depth; _role_key), all of them when tied:
    'left central midfielder' -> ['left defensive midfielder'] in a 4-2-3-1, 'striker' -> ['right striker',
    'left striker'] in a 3-5-2."""
    if role in roles: return [role]
    a = _role_key(role)
    d = {r: abs(_role_key(r)[0] - a[0]) * 10 + abs(_role_key(r)[1] - a[1]) * 3 + abs(_role_key(r)[2] - a[2])
         for r in roles}
    return [r for r in roles if d[r] == min(d.values())]


def mapped_minutes(D, team, roles):
    """Player x role table of minutes, every role played (any formation) mapped to its nearest role of `roles`
    (split equally between equally near roles)."""
    s = D['segments']; s = s[s.team == team]
    m = s.groupby(['player', 'role']).sec.sum().reset_index()
    near = {r: nearest_roles(r, roles) for r in m.role.unique()}
    m['mapped'] = m.role.map(near); m = m.explode('mapped')
    m['min'] = m.sec / 60 / m.role.map(lambda r: len(near[r]))
    return m.pivot_table(index='player', columns='mapped', values='min', aggfunc='sum', fill_value=0)


def _assign(W):
    """Hungarian algorithm: rows -> distinct columns maximising the total of W (n rows <= m columns). Returns the
    column of every row."""
    W = np.asarray(W, float); n, m = W.shape; C = W.max() - W                   # minimise cost
    u, v, p, way = np.zeros(n + 1), np.zeros(m + 1), np.zeros(m + 1, int), np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0] = i; j0 = 0; minv = np.full(m + 1, np.inf); used = np.zeros(m + 1, bool)
        while True:
            used[j0] = True; i0 = p[j0]; delta = np.inf; j1 = 0
            for j in range(1, m + 1):
                if used[j]: continue
                cur = C[i0 - 1, j - 1] - u[i0] - v[j]
                if cur < minv[j]: minv[j] = cur; way[j] = j0
                if minv[j] < delta: delta = minv[j]; j1 = j
            for j in range(m + 1):
                if used[j]: u[p[j]] += delta; v[j] -= delta
                else: minv[j] -= delta
            j0 = j1
            if p[j0] == 0: break
        while True:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
            if j0 == 0: break
    out = np.zeros(n, int)
    for j in range(1, m + 1):
        if p[j]: out[p[j] - 1] = j - 1
    return out


def best_fit(D, team, roles):
    """{role: player} maximising the total mapped minutes (mapped_minutes) of the XI, one role per player: two
    players who share a main role can both start when one of them also covers a free role (Cagliari: Romano and
    Adopo both right central midfielders; Adopo also plays on the right of the attacking pair)."""
    M = mapped_minutes(D, team, roles).reindex(columns=roles, fill_value=0)
    if len(M) < len(roles): M = M.reindex(list(M.index) + [None] * (len(roles) - len(M)), fill_value=0)
    cols = _assign(M.T.values)
    return {r: (M.index[c] if M.iat[c, i] > 0 else None) for i, (r, c) in enumerate(zip(roles, cols))}


def main_roles_in(D, team, roles):
    """Per player: main role among `roles` after mapping his minutes in every role (any formation) to the nearest role
    of `roles` (split equally between equally near roles), and his total minutes."""
    s = D['segments']; s = s[s.team == team]
    m = s.groupby(['player', 'role']).sec.sum().reset_index()
    near = {r: nearest_roles(r, roles) for r in m.role.unique()}
    m['mapped'] = m.role.map(near); m = m.explode('mapped')
    m['sec'] = m.sec / m.role.map(lambda r: len(near[r]))
    g = m.groupby(['player', 'mapped']).sec.sum().reset_index().sort_values('sec')
    main = g.drop_duplicates('player', keep='last').set_index('player').mapped
    return pd.DataFrame({'main_role': main, 'minutes': m.groupby('player').sec.sum() / 60})


def formation_roles(D, fid):
    """Role names of the 11 slots of Opta formation `fid` (as learnt for this league in D['segments']), in XI fill
    order (_role_key)."""
    s = D['segments']; s = s[s.formation.astype(int) == int(fid)]
    roles = s.groupby('slot').role.agg(lambda v: v.mode().iat[0])
    roles = [roles[k] for k in roles.index if int(k) >= 1]
    return sorted(roles, key=_role_key)


def team_roles(D, team):
    """(formation id, roles in fill order) of the team's most used starting formation."""
    fid = int(formation_usage(D, team).index[0])
    return fid, formation_roles(D, fid)


def role_usage(D, team):
    """Starts (in the role at kick-off) and minutes per (role, player) for one team."""
    s = D['segments']; s = s[s.team == team]
    first = s.sort_values('sec', ascending=False).drop_duplicates(['match_id', 'playerId'])  # role a starter began in
    st = s[s.starter].groupby(['match_id', 'playerId']).head(1)
    starts = st.groupby(['role', 'player']).size().rename('starts')
    mins = (s.groupby(['role', 'player']).sec.sum() / 60).rename('minutes')
    return pd.concat([starts, mins], axis=1).fillna(0).astype({'starts': int}).reset_index()

def player_usage(D, team):
    """Per player: matches played, starts, sub appearances, minutes and main role (most minutes)."""
    s = D['segments']; s = s[s.team == team]
    g = s.groupby('player')
    out = pd.DataFrame(
        {
            'apps': g.match_id.nunique(),
            'starts': s[s.starter].groupby('player').match_id.nunique(),
            'minutes': g.sec.sum() / 60,
            'main_role': s.groupby(['player', 'role'])
            .sec.sum()
            .reset_index()
            .sort_values('sec')
            .drop_duplicates('player', keep='last')
            .set_index('player')
            .role,
        }
    )
    out['starts'] = out.starts.fillna(0).astype(int); out['sub_apps'] = out.apps - out.starts
    return out.sort_values('minutes', ascending=False)

# how common_xi fills a role: 'best_fit' (default since 8 Dec 2026), 'main_role_minutes' (1-8 Dec), 'role_starts'
XI_RULE = 'best_fit'                    # since 8 Dec 2026 (reports and club pages)
XI_RULE_TEXT = {
    'main_role_minutes': 'Most league minutes among the players whose main role (most minutes; minutes in other '
                         'formations count for the nearest role) is that role',
    'role_starts': 'Most starts in each role',
    'best_fit': 'The eleven that together have the most league minutes in these roles (minutes in other formations '
                'count for the nearest role), one role per player',
}


def common_xi(D, team, roles=None, overrides=None, by=None):
    """One player per role of `roles` (default: the team's most used starting formation, team_roles): overrides
    {role: player name} first, then by `by` (default XI_RULE) among players not yet
    picked: 'main_role_minutes' = most total minutes among the players whose main role (main_roles_in) is that role -
    roles that nobody has as main role fall back to 'role_starts'; 'role_starts' = most starts in the role (ties:
    minutes in the role). Returns role, player, starts and minutes in that role, how the pick was made, and the
    player's total minutes."""
    by = by or XI_RULE
    roles = roles or team_roles(D, team)[1]               # default: the team's most used formation
    assert by in XI_RULE_TEXT, f'common_xi: by must be one of {list(XI_RULE_TEXT)}'
    ru = role_usage(D, team); pu = main_roles_in(D, team, roles); overrides = overrides or {}
    picked, rows = set(), []
    for role in roles:  # overrides are reserved first so auto picks cannot take them
        if role in overrides: picked.add(overrides[role])
    for role in roles:
        cand = ru[ru.role == role].sort_values(['starts', 'minutes'], ascending=False)
        if role in overrides:
            p = overrides[role]; how = 'analyst'
        else:
            free = cand[~cand.player.isin(picked)]
            main = pu[(pu.main_role == role) & ~pu.index.isin(picked)].minutes
            if by == 'best_fit':
                fit = fit if 'fit' in dir() else best_fit(D, team, roles)
                p = fit.get(role) if fit.get(role) not in picked else None
                p = p or (main.idxmax() if len(main) else free.player.iloc[0] if len(free) else None)
                how = 'best fit, mapped minutes'
            elif by == 'main_role_minutes' and len(main):
                p = main.idxmax(); how = 'most minutes, main role'
            else:
                p = free.player.iloc[0] if len(free) else None; how = 'most starts'
            picked.add(p)
        r = cand[cand.player == p]
        rows.append(
            dict(
                role=role,
                player=p,
                role_starts=int(r.starts.sum()),
                role_minutes=float(r.minutes.sum()),
                pick=how,
                total_minutes=float(pu.minutes.get(p, 0)),
            )
        )
    return pd.DataFrame(rows)

def substitutes(D, team, xi, n=12):
    """Most-used players outside the XI, by minutes."""
    pu = player_usage(D, team)
    return pu[~pu.index.isin(xi.player)].head(n)

# ---- pitch layout of a line-up card: one row per line of the formation, players spread evenly across each row
ROW_SPAN = {1: 0, 2: 46, 3: 62, 4: 70, 5: 80}      # width used by a row of n players, % of the pitch width


def xi_layout(fid, roles=None, top=13, line=72, gk=90):
    """{role: (x, y)} in % of a vertical pitch for Opta formation `fid` (core.OPTA_ROWS): goalkeeper at `gk`, the
    defensive line at `line`, the last line at `top`, the lines between evenly spaced; within a row, players evenly
    spread over ROW_SPAN, left to right. Formations without a template: None (fall back to report.xi_position)."""
    rows = gc.OPTA_ROWS.get(int(fid))
    if not rows: return None
    out, out_rows = {}, rows[1:]
    k = len(out_rows)
    for i, row in enumerate(out_rows):
        y = line - (line - top) * i / max(k - 1, 1); n = len(row); span = ROW_SPAN.get(n, 84)
        for j, (_, nm) in enumerate(row):
            dy = 7 if n > 2 and nm == 'defensive midfielder' else 0      # the holding player of a wide row sits deeper
            out[nm] = (round(50 - span / 2 + span * j / max(n - 1, 1), 1) if n > 1 else 50.0, round(y + dy, 1))
    out[rows[0][0][1]] = (50.0, float(gk))
    return out

