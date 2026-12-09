# Inter Milan - 99_report section templates (archived 8 Dec 2026)

The NOTES_* dictionaries of notebooks/gamemodel/99_report.ipynb, word for word, as they were when the notebook
left the report pipeline. Their numbers now come from the automatic findings and their judgement lines are in
notes/inter-milan.md (review: "Inter report notes: draft split for review"). Kept in case a wording is wanted back.

```python
NOTES_BUILDUP = {
    'assessment': """Inter adopts a patient build-up phase relying more on the passing quality of its interpreters 
    rather than on carries and 1-on-1 takes, which the current roster lacks in potential of. 
    The _regista_ (CDM) often drops into the defensive line to work with the center back and one of the _braccetti_ 
    (LCB/RCB), with a preference for the left side, where the distribution quality of Bastoni/Augusto is preferred, 
    while the other one joins the midfield line. The wingbacks get higher, in line with the midfield and 
    hugging the touchline to stretch the opponents’ press. The main goal in this phase is to beat the 
    opponents’ first press centrally, since Inter prefers to use lateral areas further up to 
    pitch to create crossing opportunities. 
    """,
            'league': """**Strengths**
    - Ball leaves the own third with control in {progress_pct:.0f}% of episodes ({progress_pct.rank}); the sequence
    later reaches the final third in {reach_final_third_pct:.0f}% ({reach_final_third_pct.rank}).
    - Short build-up play rarely results in the ball being lost ({lost_short_pct:.1f}% of episodes,
    {lost_short_pct.fewest}; {lost_short_pm:.1f} per match, {lost_short_pm.fewest})

    **Weaknesses**
    - When the ball is lost, the opponents reach {opp_xg_after_loss_pm:.2f} xG, {opp_xg_after_loss_pm.rank}
    
    **Style & Preferences**
    - Patient build-up ({passes_per_episode.rank} in passes per build-up episode) that favors short goal kicks
    ({gk_short_pct:.0f}%, {gk_short_pct.rank}) followed by short passes and carries ({short_exit_pct:.0f}%,
    {short_exit_pct.rank}) rather than long balls ({went_long_pct:.0f}%, {went_long_pct.rank})
    - No clear preference on exit direction ({exit_left_pct:.0f}% / {exit_centre_pct:.0f}% / {exit_right_pct:.0f}%
    left-center-right split)
    """,
    'Q6': """- {pn_passes_pm:.0f} completed open-play passes inside the own third per match between the 11 most played
    positions (league average: {pn_passes_pm.avg:.0f})
    - Most frequent links (all players): 
        - {link[1]} 
        - {link[2]} 
        - {link[3]}
    - Most involved movement players in the own-third passing (made per90, received per90, total per90): 
        - {involved[1]}
        - {involved[2]} 
        - {involved[3]}
    """,
    'Q1': """- Strong preference for short goal kicks ({gk_short_pct:.0f}% end in the own third, {gk_short_pct.rank}, league
    average {gk_short_pct.avg:.0f}%)
    - Split by areas: L wing {gk_lane[L wing]:.0f}%, L half-space {gk_lane[L half-space]:.0f}%, Centre
    {gk_lane[Centre]:.0f}%, R half-space {gk_lane[R half-space]:.0f}%, R wing {gk_lane[R wing]:.0f}%
    """,
    'Q2': """_Note: given the impossibility to source tracking data, first thirds exit can be used as a proxy for line break
    passes that beat the opponent's first press_
    - Balanced distribution of exit lanes: left {exit_left_pct:.0f}%, centre {exit_centre_pct:.0f}%, right
    {exit_right_pct:.0f}% (league average {exit_left_pct.avg:.0f}% / {exit_centre_pct.avg:.0f}% /
    {exit_right_pct.avg:.0f}%)
    - Most exits through short passes ({exit_type[short pass]:.0f}%). Carries ({exit_type[carry]:.0f}%) and long passes
    ({exit_type[long pass]:.0f}%) as second option
    - Main build-up passers: 
        - {passer[1]} 
        - {passer[2]} 
        - {passer[3]}
    """,
    'Q3': """- Controlled exit in {progress_pct:.0f}% of episodes ({progress_pct.rank}); short-play loss in
    {lost_short_pct:.1f}% ({lost_short_pct.fewest})
    - Losing (n={state[losing].n}): exit short or by carry {state[losing].short:.0f}%, long-ball exit
    {state[losing].long:.0f}%, lost (short or long) {state[losing].lost:.0f}%.
    - Drawing (n={state[drawing].n}): exit short or by carry {state[drawing].short:.0f}%, long-ball exit
    {state[drawing].long:.0f}%, lost (short or long) {state[drawing].lost:.0f}%.
    - Winning (n={state[winning].n}): exit short or by carry {state[winning].short:.0f}%, long-ball exit
    {state[winning].long:.0f}%, lost (short or long) {state[winning].lost:.0f}%.
    """,
    'Q4': "",
    'Q5': """- {lost_short_pm:.1f} short-play losses per match ({lost_short_pm.fewest}) and {lost_long_pm:.1f} lost long
    balls per match ({lost_long_pm.fewest}).
    - {loss.shot} of {loss.n} ({loss.shot_pct:.0f}%) losses were followed by an opponent shot within 15 s
    ({loss.xg:.2f} xG), {loss.goals} by a goal.
    - Short-play losses mostly by {short_losers}; lost long balls mostly by {long_losers}
    """,
}

NOTES_PROGRESSION = {
    'assessment': """Once the initial pressure is beaten, the wingbacks join the offense together with the braccetto from the weak side, 
    who is in turn covered by his same-side _mezzala_ (LCM/RCM) remaining lower and joining the two center backs in creating the last line. 
    Depending on the opposing team, Inter have two preferred alternatives: if the lateral areas are covered well, 
    the idea is to find one of the forwards in the half-space between midfield and the penalty box and to overload 
    the offensive effort with runs from the mezzali or braccetti. If the opponents are instead more concerned with covering 
    the center of the pitch, the ball is directed to the lateral areas where the wingback often form triangles with their 
    same side mezzala and braccetto. In this phase, Inter favors a fluid relational play, where players are free to 
    exchange position with each other, again exploiting the technical quality of its players rather than relying on individual take-ons.""",
    'league': """**Strengths**
    - {entry_pct:.0f}% of episodes enter the final third with control ({entry_pct.rank}, league avg
    {entry_pct.avg:.0f}%) and {box_after_pct:.0f}% reach the penalty box ({box_after_pct.rank}, league avg
    {box_after_pct.avg:.0f}%)
    - {lost_pct:.0f}% of episodes result in turnovers ({lost_pct.rank}, league avg {lost_pct.avg:.0f}%)
    - Open-play xG per 100 progression episodes: {xg_per_100:.2f} ({xg_per_100.rank}; league average
    {xg_per_100.avg:.2f})
    - {prog_pass_pm:.1f} progressive passes per match ({prog_pass_pm.rank}, league avg {prog_pass_pm.avg:.1f}) and
    {prog_carry_pm:.1f} progressive carries ({prog_carry_pm.rank}, league avg {prog_carry_pm.avg:.1f})

    **Weaknesses/Threats**
    - When the ball is lost, the opponents reach {opp_xg_after_loss_pm:.2f} xG per match, {opp_xg_after_loss_pm.rank}
    (league avg {opp_xg_after_loss_pm.avg:.2f})

    **Style & Preferences**
    - Patient circulation: {passes_per_episode:.1f} passes per episode ({passes_per_episode.rank}, league avg
    {passes_per_episode.avg:.1f})
    - Left side passes, right side carries:
        - LWB carries {wb[left].carry:.0f}%, forward passes {wb[left].fwd:.0f}% (league avg {wb[left].carry_avg:.0f}%,
        {wb[left].fwd_avg:.0f}%)
        - RWB carries {wb[right].carry:.0f}%, forward passes {wb[right].fwd:.0f}% (league avg
        {wb[right].carry_avg:.0f}%, {wb[right].fwd_avg:.0f}%)
    - Plays it safe when ahead: when winning, entries drop from {state[drawing].entry:.0f}% to
    {state[winning].entry:.0f}% and returns to the own third double from {state[drawing].back:.0f}% to
    {state[winning].back:.0f}%.
    """,
    'Q6': """- {pn_passes_pm:.0f} completed open-play passes inside the middle third per match between the 11 most
    played positions (league average: {pn_passes_pm.avg:.0f})
    - Most frequent links:
        - {link[1]}
        - {link[2]}
        - {link[3]}
    - Most involved movement players in the middle-third passing (made per90, received per90, total per90):
        - {involved[1]}
        - {involved[2]}
        - {involved[3]}
    """,
    'Q1': """- {touches_pm:.0f} own touches per match in middle-third episodes ({touches_pm.rank});
    {passes_per_episode:.1f} passes per episode ({passes_per_episode.rank}, league avg {passes_per_episode.avg:.1f})
    - Touches by lane (left wing, left half-space, centre, right half-space, right wing): {touch_lane[L wing]:.0f}%,
    {touch_lane[L half-space]:.0f}%, {touch_lane[Centre]:.0f}%, {touch_lane[R half-space]:.0f}%,
    {touch_lane[R wing]:.0f}%
    - Back to own third, by game state: losing {state[losing].back:.0f}%, drawing {state[drawing].back:.0f}%, winning
    {state[winning].back:.0f}%; final-third entries {state[losing].entry:.0f}%, {state[drawing].entry:.0f}%,
    {state[winning].entry:.0f}%
    """,
    'Q2': """- {entry_pct:.0f}% of middle-third episodes enter the final third ({entry_pct.rank}, league avg
    {entry_pct.avg:.0f}%), and the sequence reaches the box after {box_after_pct:.0f}% of episodes
    ({box_after_pct.rank}, league avg {box_after_pct.avg:.0f}%)
    - {lost_pct:.0f}% of middle-third episodes result in a turnover ({lost_pct.rank}); {loss.shot} of {loss.n} losses
    ({loss.shot_pct:.0f}%) are followed by an opponent open-play shot within 15 s ({opp_xg_after_loss_pm:.2f} xG per
    match, {opp_xg_after_loss_pm.rank})
    - {shot_eps.n} middle-third episodes ({shot_eps.pct:.0f}%) lead to an open-play shot ({shot_eps.xg:.1f} xG,
    {shot_eps.goals} goals) - {xg_per_100:.2f} xG per 100 episodes ({xg_per_100.rank})
    """,
    'Q3': """- {lost_pm:.1f} middle-third losses per match ({lost_pm.fewest}). {loss.shot} of {loss.n}
    ({loss.shot_pct:.0f}%) turnovers are followed by an opponent open-play shot within 15 s
    ({opp_xg_after_loss_pm:.2f} xG per match, {opp_xg_after_loss_pm.rank})
    """,
    'Q4': """- Entries by lane (left wing, left half-space, centre, right half-space, right wing): {entry_lane[L wing]:.0f}%,
    {entry_lane[L half-space]:.0f}%, {entry_lane[Centre]:.0f}%, {entry_lane[R half-space]:.0f}%,
    {entry_lane[R wing]:.0f}%
    - Entry method: short pass {entry_short_pct:.0f}% ({entry_short_pct.rank}), long pass {entry_long_pct:.0f}%
    ({entry_long_pct.rank}), carry {entry_carry_pct:.0f}% ({entry_carry_pct.rank})
    - {prog_pass_pm:.1f} progressive passes per match from the middle third ({prog_pass_pm.rank}) and
    {prog_carry_pm:.1f} progressive carries ({prog_carry_pm.rank})
    """,
    'Q5': """- Progressive actions from the middle third by position:
        - {prog_role[1]}
        - {prog_role[2]}
        - {prog_role[3]}
    - Highest per 90 (≥ 270 min):
        - {progressor[1]}
        - {progressor[2]}
        - {progressor[3]}
    """,
}

NOTES_FINISHING = {
    'assessment': """
    When the last third is reached, Inter try to move as many players as possible forward, often bringing 8 to 9 
    players to the edge of the opponents’ box. The wingbacks play in line with the forwards together with the 
    ball-side mezzala and the weak-side braccetto, while their counterparts remain slightly deeper to help recycling 
    the ball and offer preemptive covers in case the ball is lost. To leverage the high numbers of players joining the attack, 
    Inter favor distributing on lateral areas to either resolve to crossing solutions (with a preference for the left side) or 
    cutback passes to find runs from the mezzali. 
    """,
    'league': """**Strengths**
    - {n_episodes} last-third episodes in {n_matches} matches: {episodes_pm:.1f} per match ({episodes_pm.rank}, league
    avg {episodes_pm.avg:.1f})
    - {box_pct:.0f}% reach the box ({box_pct.rank}, league avg {box_pct.avg:.0f}%), {shot_pct:.0f}% produce a shot
    ({shot_pct.rank}, league avg {shot_pct.avg:.0f}%) and {lost_pct:.0f}% are lost ({lost_pct.rank}, league avg
    {lost_pct.avg:.0f}%)
    -  Open-play from settled attacks: 
        - xG: {xg_pm:.2f} per match ({xg_pm.rank}; league avg {xg_pm.avg:.2f})
        - Goals: {goals_pm:.2f} per match ({goals_pm.rank}, league avg {goals_pm.avg:.2f})
    
    **Weaknesses/Threats**
    - Little 1-v-1 threat on the left wing:
        - {takeon_lwing_pm:.1f} take-ons per match in the left wing lane of the last third ({takeon_lwing_pm.rank},
        league avg {takeon_lwing_pm.avg:.1f}) vs {takeon_rwing_pm:.1f} on the right ({takeon_rwing_pm.rank}, league
        avg {takeon_rwing_pm.avg:.1f})
        - {carry_share_lwing_pct:.0f}% of left-wing box entries are carries ({carry_share_lwing_pct.rank}, league avg
        {carry_share_lwing_pct.avg:.0f}%) vs {carry_share_rwing_pct:.0f}% on the right ({carry_share_rwing_pct.rank},
        league avg {carry_share_rwing_pct.avg:.0f}%)
    
    **Style & Preferences**
    - Profile map ({profile.quadrant}):
        - Width at the {profile.width} league percentile
        - Threat at the {profile.threat} league percentile""",
    'Q6': """- {pn_passes_pm:.0f} completed open-play passes inside the final third per match between the 11 most played
    positions ({pn_passes_pm.rank}, league avg {pn_passes_pm.avg:.0f})
    - Most frequent links:
        - {link[1]}
        - {link[2]}
        - {link[3]}
    - Most involved in the last third per 90 (≥ 270 min; passes made, received, total):
        - {involved[1]}
        - {involved[2]}
        - {involved[3]}
    - {zone14_touch_pct:.0f}% of last-third touches in Zone 14 ({zone14_touch_pct.rank}, league avg
    {zone14_touch_pct.avg:.0f}%)""",
    'Q1': """- {box_pct:.0f}% of last-third episodes reach the box ({box_pct.rank}, league avg {box_pct.avg:.0f}%)
    - {shots_outside_box_pct:.0f}% of open-play shots are taken from outside the box ({shots_outside_box_pct.rank},
    league avg {shots_outside_box_pct.avg:.0f}%)
    - Box entries by method:
        - {entry_pass_share_pct:.0f}% pass ({entry_pass_share_pct.rank}, league avg {entry_pass_share_pct.avg:.0f}%)
        - {entry_cross_share_pct:.0f}% cross ({entry_cross_share_pct.rank}, league avg {entry_cross_share_pct.avg:.0f}%)
        - {entry_carry_share_pct:.0f}% carry ({entry_carry_share_pct.rank}, league avg {entry_carry_share_pct.avg:.0f}%)
    - Box entries by lane:
        - {entry_lwing_pct:.0f}% left wing ({entry_lwing_pct.rank}, league avg {entry_lwing_pct.avg:.0f}%)
        - {entry_lhs_pct:.0f}% left half-space ({entry_lhs_pct.rank}, league avg {entry_lhs_pct.avg:.0f}%)
        - {entry_centre_pct:.0f}% centre ({entry_centre_pct.rank}, league avg {entry_centre_pct.avg:.0f}%)
        - {entry_rhs_pct:.0f}% right half-space ({entry_rhs_pct.rank}, league avg {entry_rhs_pct.avg:.0f}%)
        - {entry_rwing_pct:.0f}% right wing ({entry_rwing_pct.rank}, league avg {entry_rwing_pct.avg:.0f}%)
    - Highest open-play xG within 10 s per box entry, by lane and method (percentile against teams that have 
        at least 5 entries of the same kind):
        - {best_entry[1]}
        - {best_entry[2]}
        - {best_entry[3]}""",
    'Q2': """- {shots_pm:.1f} open-play shots per match from settled attacks ({shots_pm.rank}, league avg {shots_pm.avg:.1f}),
    {xg_pm:.2f} xG ({xg_pm.rank}, league avg {xg_pm.avg:.2f})
    - Biggest sources of xG per match:
        - {xg_source[1]}
        - {xg_source[2]}
        - {xg_source[3]}
    - Biggest sources of xG per shot (at least 5 shots):
        - {xgps_source[1]}
        - {xgps_source[2]}
        - {xgps_source[3]}""",
    'Q5': """- {shot_profile}: {shots_pm:.1f} open-play shots per match ({shots_pm.rank}, league avg {shots_pm.avg:.1f}),
        {xg_per_shot:.3f} xG per shot ({xg_per_shot.rank}; league avg {xg_per_shot.avg:.3f})
        - {on_target_pct:.0f}% of shots on target ({on_target_pct.rank})
        - Per match:
            - xG {xg_pm:.2f} → xGOT {xgot_pm:.2f} ({xgot_pm.rank}) → goals {goals_pm:.2f}
            - xGOT − xG: {xgot_minus_xg_pm:+.2f} (league avg {xgot_minus_xg_pm.avg:+.2f})
            - goals − xGOT: {goals_minus_xgot_pm:+.2f} (league avg {goals_minus_xgot_pm.avg:+.2f})""",
    'Q4': """- {cross_profile}: {crosses_pm:.1f} open-play crosses per match ({crosses_pm.rank}, league avg
        {crosses_pm.avg:.1f}), {cross_cmp_pct:.0f}% completed ({cross_cmp_pct.rank}, league avg {cross_cmp_pct.avg:.0f}%)
        - {cross_xg_per_100:.1f} xG within 10 s per 100 crosses ({cross_xg_per_100.rank}; league avg
        {cross_xg_per_100.avg:.1f})
        - Crosses from the left / right: {crosses_left_pm:.1f} / {crosses_right_pm:.1f} per match""",
    'Q7': """- Highest xG per 90 (≥ 270 min):
            - {shooter[1]}
            - {shooter[2]}
            - {shooter[3]}
        - Highest xA per 90 (≥ 270 min):
            - {creator[1]}
            - {creator[2]}
            - {creator[3]}""",
}

NOTES_TRANSITION = {
    'assessment': """ """,
    'league': """
        - {profile.name}: Directness at the {profile.directness} league percentile, Threat at the {profile.threat}.
        - From regain to goal, Inter outperform the league up to the shot: they reach the box {funnel[box].pm:.1f} times
          per match ({funnel[box].pm.rank}; league {funnel[box].avg:.1f}) and shoot {funnel[shots].pm:.1f} times
          ({funnel[shots].pm.rank}). The advantage disappears after the shot: {funnel[on_target].pm:.1f} shots on target
          ({funnel[on_target].diff:+.0f}%), {funnel[xg].pm:.2f} xG ({funnel[xg].diff:+.0f}%) and {funnel[goals].pm:.2f} goals
          per match ({funnel[goals].pm.rank}, {funnel[goals].diff:+.0f}%) - based on {n_shots} shots.
        """,
        'Q1': """
            - Average regain height {regain_height:.1f} ({regain_height.rank}; league avg {regain_height.avg:.1f}); own / middle /
              final third {regain_own_pct:.0f}% / {regain_middle_pct:.0f}% / {regain_final_pct:.0f}% (league avg
              {regain_own_pct.avg:.0f}% / {regain_middle_pct.avg:.0f}% / {regain_final_pct.avg:.0f}%)
            - Open-play regains per match: {regains_pm:.1f} ({regains_pm.rank}, league avg {regains_pm.avg:.1f})
            - Most regains per 90 (outfield, ≥ 270 min):
                - {regainer_v[1].name} {regainer_v[1].p90:.1f} p90
                - {regainer_v[2].name} {regainer_v[2].p90:.1f} p90
                - {regainer_v[3].name} {regainer_v[3].p90:.1f} p90
        """,
        'Q2': """
            - First action after regain: progressive {first_forward_pct:.0f}% ({first_forward_pct.rank}, league avg
              {first_forward_pct.avg:.0f}%), secure {first_secure_pct:.0f}% (league avg {first_secure_pct.avg:.0f}%), other
              {first_none_pct:.0f}% (league avg {first_none_pct.avg:.0f}%)
            - First action by game state: {state_first_splits}
        """,
        'Q3': """
            - Metres gained towards goal in the first 5 s: {gain5_m:.1f} ({gain5_m.rank}, league avg {gain5_m.avg:.1f})
            - Box reached within 10 s: {box_pct:.1f}% of regains ({box_pct.rank}, league avg {box_pct.avg:.1f}%); from the same
              regain spots an average team would reach it {box_exp:.1f}% of the time, so {box_vs_exp:+.1f} points above
              expected ({box_vs_exp.rank}) - {speed_profile}
            - Median time from regain to the box: {sec_to_box:.1f} s (league avg {sec_to_box.avg:.1f} s)
            - Outcome by regain third: 
                - middle third: box entry {third[middle].box:.0f}% (league {third[middle].avg_box:.0f}%), shot
                  {third[middle].shot:.1f}% (league {third[middle].avg_shot:.1f}%)
                - final third: box entry {third[final].box:.0f}% (league
                  {third[final].avg_box:.0f}%), shot {third[final].shot:.1f}% (league {third[final].avg_shot:.1f}%)
        """,
        'Q4': """
            - {shot_profile}: {shots_pm:.1f} per match ({shots_pm.rank}, league avg {shots_pm.avg:.1f}). {xg_per_shot:.3f}
              xG per shot ({xg_per_shot.rank}, league avg {xg_per_shot.avg:.3f})  
            - Transitions produce {xg_share_pct:.0f}% of Inter's open-play xG ({xg_share_pct.rank}, league avg
              {xg_share_pct.avg:.0f}%) - based on {n_shots} shots
            - {shots_in_box_pct:.0f}% of transition shots from inside the box ({shots_in_box_pct.rank}, league avg
              {shots_in_box_pct.avg:.0f}%), yet only {big_chance_pct:.0f}% are big chances ({big_chance_pct.rank}, league avg
              {big_chance_pct.avg:.0f}%) and {on_target_pct:.0f}% are on target ({on_target_pct.rank}, league avg
              {on_target_pct.avg:.0f}%)
        """,
    'Q5': '',   # 2.5 Passing Network
}

NOTES_DEF_ORG = {'assessment': """ """, 'Q1': """ """}
```
