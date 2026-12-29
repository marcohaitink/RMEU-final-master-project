"""Unit tests that need no data: run with `python scripts/check.py --only unit` or `pytest tests`.
Each one pins a rule or a bug fixed before, so it cannot come back."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))

import pandas as pd  # noqa: E402
from fmptool import leagues  # noqa: E402


# ---- leagues
def test_league_lookup():
    assert leagues.get('la-liga').name == 'La Liga'
    assert leagues.get('Primera-Divisi-n').key == 'la-liga'
    assert leagues.get('UEFA Champions League').key == 'ucl'
    assert leagues.is_europe('uecl') and not leagues.is_europe('serie-a')
    assert leagues.season_key('2026/27') == '2026-2027'
    assert leagues.of_folder('UEFA-Europa-League_2026-2027_abc').key == 'uel'
    assert len(leagues.LEAGUES) == 8


# ---- round labels (weekly freeze across competitions, 10 Dec)
def _fx(rows):
    cols = ['match_id', 'date', 'time', 'week', 'stage', 'home_id', 'away_id']
    return pd.DataFrame(rows, columns=cols)


def test_round_labels():
    import build_reports as br
    fx = _fx([['a', '2026-12-09', '20:00', 6, 'League Stage', 'x', 'y'],
              ['b', '2027-02-17', '20:00', None, 'Round of 16', 'x', 'z'],
              ['c', '2027-03-10', '20:00', None, 'Round of 16', 'z', 'x'],
              ['d', '2026-07-22', '18:00', None, '2nd Qualifying Round', 'q', 'r']])
    lab = {r.match_id: br._label('ucl', r._asdict(), fx) for r in fx.itertuples()}
    assert lab == {'a': 'UCL MD6', 'b': 'UCL R16 1st leg', 'c': 'UCL R16 2nd leg', 'd': 'UCL Q2'}
    assert br._label('serie-a', {'week': 15}, fx) == 'GW15'


# ---- safety: the public repository refuses data and third-party files
def test_commit_check_blocks_data():
    import check_commit as cc
    for p in ['data/x.parquet', 'assets/players/a.png', 'outputs/store/x.csv', 'scoresway_app/app.py',
              'sofascore_app/serie_a_ratings.csv', 'elsewhere/ratings.csv', 'a/b.pkl',
              'report.docx', 'site.tgz']:
        assert cc.is_blocked(p), p
    for p in ['fmptool/leagues.py', 'docs/mop/club.js', 'CLAUDE.md', 'principles/safety.md']:
        assert not cc.is_blocked(p), p


def test_no_blocked_file_is_tracked():
    """SofaScore ratings sat in the public repository until 24 Dec: the check only looked at newly staged files."""
    import subprocess
    import check_commit as cc
    p = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, text=True)
    if p.returncode: return                             # not a git checkout
    bad = [f for f in p.stdout.split('\0') if f and cc.is_blocked(f)]
    assert not bad, bad


def test_site_copy_leaves_out_drafts_and_refuses_data():
    import tempfile
    import stage_site
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / 'docs', Path(d) / 'out'
        for f in ['index.html', 'README.md', 'build_blog.py', 'blog/index.html', 'blog/drafts/x.md', 'mop/data/a.json']:
            (src / f).parent.mkdir(parents=True, exist_ok=True); (src / f).write_text('x')
        assert stage_site.stage(src, dst) == []
        got = sorted(p.relative_to(dst).as_posix() for p in dst.rglob('*') if p.is_file())
        assert got == ['.nojekyll', 'blog/index.html', 'index.html', 'mop/data/a.json']
        (src / 'mop/ratings.csv').write_text('x')
        assert stage_site.stage(src, dst) == ['mop/ratings.csv: data file or notebook']


def test_download_finds_seasons_on_disk():
    """24 Dec: the weekly download stopped because its season-id file had been renamed; ids now come from disk."""
    import tempfile
    import download_events as de
    with tempfile.TemporaryDirectory() as d:
        for f in ['Serie-A_2025-2026_old1', 'Serie-A_2026-2027_new1', 'UEFA-Champions-League_2026-2027_cup1', 'Other_x']:
            (Path(d) / f).mkdir()
        got = [(e['league'], e['season'], e['id']) for e in de.entries_on_disk(d)]
    assert got == [('Serie A', '2025/2026', 'old1'), ('Serie A', '2026/2027', 'new1'),
                   ('UEFA Champions League', '2026/2027', 'cup1')]


def test_serie_c_keeps_only_inter_u23():
    sys.path.insert(0, str(ROOT / 'scripts'))
    import download_events as de
    u23 = leagues.only_team('serie-c')[0]
    game = lambda i, h, a: {'matchInfo': {'id': i, 'contestant': [{'id': h}, {'id': a}]}}
    feed = lambda session, outlet, tmcl: [game('m1', u23, 'x'), game('m2', 'x', 'y'), game('m3', 'y', u23)]
    listed = de.one_club_only(feed, [dict(league='Serie C', id='c'), dict(league='Serie A', id='a'),
                                     dict(league='', id='z')])
    assert [m['matchInfo']['id'] for m in listed(None, None, 'c')] == ['m1', 'm3']
    assert len(listed(None, None, 'a')) == 3 and len(listed(None, None, 'z')) == 3
    # collected, but outside the leagues that get reports, percentiles and ratings
    assert 'serie-c' not in [x.key for x in leagues.LEAGUES] and leagues.only_team('serie-a') is None


def test_new_season_is_not_skipped_silently():
    import datetime
    import download_events as de
    assert leagues.expected_season(datetime.date(2027, 7, 31)) == '2026-2027'
    assert leagues.expected_season(datetime.date(2027, 8, 1)) == '2027-2028'
    e = [dict(league='Serie A', season='2025/2026', id='a'), dict(league='Serie A', season='2026/2027', id='b')]
    assert de.old_season_warnings(e, '2026-2027') == []
    assert len(de.old_season_warnings(e, '2027-2028')) == 1


def test_weekly_job_uploads_once_with_its_status():
    """24 Dec: a second, silent upload only for the status file kept the job running 8 minutes after 'status:'."""
    sh = (ROOT / 'scripts' / 'weekly_mac.sh').read_text(encoding='utf-8')
    assert sh.count('data_sync.py push') == 1
    assert sh.index('\nwrite_status\n') < sh.index('data_sync.py push')


def test_review_comment_does_not_cancel_the_review():
    """24 Dec: the review's comment started a second run in the same concurrency group and cancelled the review."""
    f = ROOT / '.github' / 'workflows' / 'claude-review.yml'
    if f.exists():
        assert 'group: claude-review-${{ github.event_name }}' in f.read_text(encoding='utf-8')


def test_footer_date_comes_from_the_site_data():
    """24 Dec: the date was written into site.js on the Mac, so publishing from a cloud session showed an old one."""
    import json
    import tempfile
    import stage_site
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / 'docs', Path(d) / 'out'
        (src / 'assets/js').mkdir(parents=True); (src / 'mop/data').mkdir(parents=True)
        original = (ROOT / 'docs/assets/js/site.js').read_text(encoding='utf-8')
        (src / 'assets/js/site.js').write_text(original, encoding='utf-8')
        idx = dict(built='2026-12-29T07:01:02', home=dict(league='serie-a'), leagues=[dict(key='serie-a', week=17)])
        (src / 'mop/data/index.json').write_text(json.dumps(idx))
        assert stage_site.stage(src, dst) == []
        out = (dst / 'assets/js/site.js').read_text(encoding='utf-8')
        assert "updated: '29 Dec 2026'" in out and "dataThrough: 'Matchweek 17'" in out
        assert (src / 'assets/js/site.js').read_text(encoding='utf-8') == original


def test_generated_site_data_is_ignored():
    gi = (ROOT / '.gitignore').read_text()
    for line in ['/data/', '/assets/', '/outputs/', '/docs/mop/data/', '/docs/mop/img/', '/docs/reports/']:
        assert line in gi, line


# ---- argparse prefix trap (9 Dec: `--out` was read as `--outlet` and every request got HTTP 403)
def test_no_abbreviated_options():
    for f in ['scripts/download_events.py', 'scripts/weekly_update.py', 'scripts/build_site.py',
              'scripts/build_reports.py', 'scripts/check.py', 'scoresway_app/scoresway_fixtures.py',
              'scoresway_app/scoresway_matchevents.py']:
        p = ROOT / f
        if not p.exists(): continue                     # scoresway_app is local only
        src = p.read_text(encoding='utf-8')
        for call in re.findall(r'ArgumentParser\((.*?)\)\n', src, re.S):
            assert 'allow_abbrev=False' in call, f'{f}: ArgumentParser without allow_abbrev=False'


# ---- player pitch maps (15 Dec): aerial losses flipped to the loser's frame, regain -> shot within 10 s
def test_role_maps():
    from fmptool.rating import profile
    base = dict(match_id='m', periodId=1, team_id='A', team='A', player='p', role='CB', is_gk=False,
                set_piece=False, end_x=None, end_y=None, xg_proxy=None, duel_loser_id=None, event_id=None)
    rows = [dict(base, action_id=1, t=100, player_id='p1', type='recovery', result='success', x=40, y=30),
            dict(base, action_id=2, t=105, player_id='p2', type='pass', result='success', x=45, y=30, end_x=80,
                 end_y=40),
            dict(base, action_id=3, t=108, player_id='p3', type='shot', result='fail', x=85, y=45),
            dict(base, action_id=4, t=300, player_id='p1', type='recovery', result='success', x=20, y=50),
            dict(base, action_id=5, t=400, player_id='p4', type='aerial', result='success', x=70, y=20, team_id='B',
                 team='B', duel_loser_id='p1')]
    a = pd.DataFrame(rows)
    shots = pd.DataFrame({c: pd.Series(dtype=float) for c in ['x', 'y', 'psxg', 'gm_y', 'gm_z', 't']}
                         | {c: pd.Series(dtype=object) for c in ['keeper_id', 'goal', 'penalty', 'match_id']})
    m = profile._role_maps(a, shots)
    reg = m['p1']['regains']
    assert [r[2] for r in reg] == [1, 0]                # first regain led to a shot within 10 s, the second did not
    lost = [d for d in m['p1']['duels'] if d[2] == 'a']
    assert lost == [[30.0, 80.0, 'a', 0]]               # flipped: 100 - 70, 100 - 20
    assert m['p3'].get('receptions', {}).get('n') == 1  # p3 received p2's pass
