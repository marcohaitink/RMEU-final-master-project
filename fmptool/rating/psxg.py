"""Post-shot xG features (pure pandas/numpy): how hard a shot on target was to save, from where it was hit and where it
crossed the goal line. Goal mouth (Opta): posts at y 45.2 / 54.8 (7.32 m), bar at z ~38 (2.44 m)."""
from __future__ import annotations

import numpy as np
import pandas as pd

PX, PY = 1.05, 0.68
GOAL_W_UNITS, GOAL_W_M = 54.8 - 45.2, 7.32
BAR_UNITS, BAR_M = 38.0, 2.44
FLAGS = ['penalty', 'direct_fk', 'head', 'other_body', 'big_chance', 'set_piece', 'fast_break', 'volley', 'one_on_one']


def features(s):
    s = s.reset_index(drop=True)
    dx = (100 - s.x) * PX; dy = (50 - s.y) * PY
    gy = (s.gm_y - 50) * GOAL_W_M / GOAL_W_UNITS              # metres from the goal centre (+ = keeper's right)
    gz = s.gm_z * BAR_M / BAR_UNITS                           # metres above the ground
    out = pd.DataFrame({
        'dist': np.hypot(dx, dy), 'angle': np.arctan2(np.abs(dy), dx),
        'open_angle': np.arctan2(GOAL_W_M * dx, dx ** 2 + dy ** 2 - (GOAL_W_M / 2) ** 2) % np.pi,
        'gm_y_abs': gy.abs(), 'gm_z': gz,
        'to_post': (GOAL_W_M / 2 - gy.abs()).clip(lower=0), 'to_bar': (BAR_M - gz).clip(lower=0),
        'corner': np.hypot((GOAL_W_M / 2 - gy.abs()).clip(lower=0), np.minimum(gz, (BAR_M - gz).clip(lower=0))),
        'far_side': (np.sign(gy) == -np.sign(s.y - 50)).astype(float),   # placed across the keeper vs near side
        'xg_proxy': s.xg_proxy.astype(float),
    })
    for f in FLAGS:
        out[f] = s[f].astype(float)
    return out.astype(np.float32)
