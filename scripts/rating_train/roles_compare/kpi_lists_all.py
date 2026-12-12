L = {
 # DM
 'Defensive Midfielder':  ['def_vaep_90', 'interceptions_padj', 'tackles_won_padj', 'recoveries_padj', 'prog_passes_90', 'aerial_pct', 'dribbled_past_padj'],
 'Deep-Lying Playmaker':  ['pass_vaep_90', 'prog_passes_90', 'final3_passes_90', 'long_pass_pct', 'prog_pass_pct', 'interceptions_padj', 'recoveries_padj'],
 'Half-Back':             ['def_vaep_90', 'interceptions_padj', 'recoveries_padj', 'aerials_won_90', 'aerial_pct', 'prog_passes_90', 'dribbled_past_padj'],
 # CM + AM merged pool (6 roles, 12 Dec): CM slots 4 roles, AM slots Attacking Midfielder vs Outlet AM
 'Central Midfielder':    ['pass_vaep_90', 'prog_passes_90', 'final3_passes_90', 'carry_vaep_90', 'recoveries_padj', 'tackles_won_padj', 'dribbled_past_padj'],
 'Box-to-Box Midfielder': ['box_entries_90', 'np_xg_90', 'prog_carries_90', 'take_ons_won_90', 'carry_vaep_90', 'recoveries_padj', 'tackles_won_padj'],
 'Channel Midfielder':    ['key_passes_90', 'xa_90', 'box_entries_90', 'crosses_ok_90', 'np_xg_90', 'final3_passes_90', 'recoveries_padj'],
 'Midfield Playmaker':    ['pass_vaep_90', 'prog_passes_90', 'final3_passes_90', 'prog_pass_pct', 'key_passes_90', 'recoveries_padj', 'interceptions_padj'],
 'Attacking Midfielder':  ['key_passes_90', 'xa_90', 'pass_vaep_90', 'final3_passes_90', 'box_entries_90', 'np_xg_90', 'carry_vaep_90'],
 'Outlet AM':             ['np_xg_90', 'shots_90', 'box_touches_90', 'xg_per_shot', 'prog_carries_90', 'take_ons_won_90', 'xa_90'],
 # wide attackers
 'Winger':                ['crosses_ok_90', 'xa_90', 'key_passes_90', 'box_entries_90', 'take_ons_won_90', 'prog_carries_90', 'np_xg_90'],
 'Inside Forward':        ['np_xg_90', 'shots_90', 'xg_per_shot', 'box_touches_90', 'take_ons_won_90', 'carry_vaep_90', 'xa_90'],
 'Wide Playmaker':        ['key_passes_90', 'xa_90', 'pass_vaep_90', 'final3_passes_90', 'prog_passes_90', 'box_entries_90', 'take_ons_won_90'],
 'Wide Outlet':           ['prog_carries_90', 'take_ons_won_90', 'carry_vaep_90', 'box_entries_90', 'np_xg_90', 'xa_90', 'key_passes_90'],
 'Wide Midfielder':       ['crosses_ok_90', 'xa_90', 'final3_passes_90', 'prog_passes_90', 'recoveries_padj', 'tackles_won_padj', 'def_vaep_90'],
 # strikers
 'Centre Forward':        ['np_xg_90', 'shots_90', 'xg_per_shot', 'box_touches_90', 'xa_90', 'key_passes_90', 'aerials_won_90'],
 'Target Forward':        ['aerials_won_90', 'aerial_pct', 'np_xg_90', 'box_touches_90', 'xg_per_shot', 'key_passes_90', 'xa_90'],
 'Poacher':               ['np_xg_90', 'xg_per_shot', 'box_touches_90', 'shots_90', 'xa_90', 'key_passes_90', 'aerials_won_90'],
 'Deep-Lying Forward':    ['key_passes_90', 'xa_90', 'pass_vaep_90', 'final3_passes_90', 'prog_passes_90', 'np_xg_90', 'carry_vaep_90'],
 'Channel Forward':       ['prog_carries_90', 'take_ons_won_90', 'carry_vaep_90', 'np_xg_90', 'box_entries_90', 'xa_90', 'shots_90'],
 # keepers (two roles, 12 Dec): shot-stopping = goals prevented (np) per 100 shots, shrunk with k = 485 shots
 'Sweeper Keeper':        ['ss_shrunk', 'open_pass_pct', 'open_passes_90', 'long_pass_pct', 'sweeper_90', 'claim_rate'],
 'Traditional Keeper':    ['ss_shrunk', 'claim_rate', 'claims_90', 'long_pass_pct', 'sweeper_90', 'open_pass_pct'],
}
LOW = {'dribbled_past_padj', 'fouls_90', 'cards_90', 'bad_touch_90'}
GROUP = {'Defensive Midfielder': 'DM', 'Deep-Lying Playmaker': 'DM', 'Half-Back': 'DM',
         'Central Midfielder': 'CM', 'Box-to-Box Midfielder': 'CM', 'Channel Midfielder': 'CM', 'Midfield Playmaker': 'CM',
         'Attacking Midfielder': 'CM', 'Outlet AM': 'CM',
         'Winger': 'WIDE', 'Inside Forward': 'WIDE', 'Wide Playmaker': 'WIDE', 'Wide Outlet': 'WIDE', 'Wide Midfielder': 'WIDE',
         'Centre Forward': 'ST', 'Target Forward': 'ST', 'Poacher': 'ST', 'Deep-Lying Forward': 'ST', 'Channel Forward': 'ST',
         'Sweeper Keeper': 'GK', 'Traditional Keeper': 'GK'}
