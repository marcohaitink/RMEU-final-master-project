# Definitions (approved by Marco)

How Squadra defines its basic objects. Change one only after agreeing it; every page and report relies on them.

- **Coordinates:** Opta 0-100, each team attacking left -> right in its own events (flip 100-x, 100-y for the other
  side). y = 0 is the RIGHT touchline. Thirds at x = 33.3 / 66.7. **Report** lanes: y = 21.1, 36.8, 63.2, 78.9 -> R
  wing,
  R half-space, Centre, L half-space, L wing. Box = x >= 83, 21.1 <= y <= 78.9. **Platform** zones: 18 = 6 equal bands
  x 3 equal lanes (y 33.3 / 66.7).
- **Possession** changes only when the other side gains control. **Sequence** = possession split at stoppages.
  **Set-piece sequences** (corners, penalties, final-third free kicks, throw-ins into the box) excluded from phases 1-4.
- **Attacking transition** = first 10 s of a sequence that starts with an open-play regain; keeper claims are not
  regains. **Carries** (derived): >= 5 m, <= 10 s. **Progressive**: >= 25% and >= 5 m closer to goal.
- **Episodes:** consecutive own-team touches in one third within one sequence, transition window excluded. Shot credit:
  each shot to one episode / sequence only.
- **xG proxy:** logistic model on league shots (no Opta xG in this feed); **xGOT** (`fn.fit_xgot`) describes placement,
  does not rate finishing.
- **Loss danger:** opponent open-play shot within 15 s of a loss. **Pressure:** no pressure events; PPDA at match level.
  **Game state** from the running score.
- **Goal kicks:** short = ends in the kicker's own third; receiver = next own-team player on the ball after a completed
  kick (`buildup.goal_kick_targets`).
- **Roles** from Opta formation slots (`role_names.json`). **Composite indices**: mean of sign-adjusted z-scores ->
  0-100 league percentile. **Reliability**: odd vs even game weeks, Spearman-Brown to a full season.
- **Goalkeeper** (`is_gk`, fixed 7 Dec): the player in the goalkeeper formation slot (`add_roles`; substitute keepers
  included); keeper-only events (claims, punches, pick-ups, smothers, sweeper actions, keeper throws - NOT goal kicks,
  centre-backs take them) only as a fallback for events without a slot. Before the fix 72 outfield players were
  flagged (carries dropped: +2,206 league-wide after the fix; Inter's Part 2 'keeper' regains 15% -> 2%).
- **Defensive phases / spells / funnels / duel intervals:** see Part 3's glossary in `do.DEF_ORG_METHOD`.
