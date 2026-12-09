"""Analyst notes as data: one Markdown file per team, notes/<team slug>.md, read by the report build.

One section per report part (the part ids of report.REPORT_STRUCTURE). Under the heading, an optional comment line
says when the note was written and which facts it rests on; the rest is the note (Markdown):

    # Inter Milan

    ## attacking-organisation
    <!-- gw: 14 | facts: bui.progress_pct rank <= 3; pro.box_after_pct rank <= 3; fin.xg_pm pct >= 80 -->
    **Build-up.** Inter adopt a patient build-up ...

    ## attacking-transition
    <!-- gw: 14 -->

A part without a section, or with an empty one, shows the empty box ('not written for this report').

Facts are checked against the season store (store.load(...)['metrics']): '<metric> rank <= 3' (rank 1 = highest
value), '<metric> rank_low <= 3' (rank 1 = lowest), '<metric> pct >= 80' (league percentile), '<metric> >= 1.2'
(the value). Operators: <=, >=, <, >, ==. The report shows a red line under a note whose facts no longer hold, and
`stale(...)` lists them for the weekly change report.

    from fmptool.gamemodel import notes as gn
    N = gn.load('inter-milan')                     # {part id: Note(text, gw, facts)}
    gn.check(N, metrics, 'Internazionale')         # fills Note.stale
"""
from __future__ import annotations
import operator, os, re
from dataclasses import dataclass, field
from pathlib import Path

from fmptool import paths

NOTES_DIR = Path(os.environ.get('FMPTOOL_NOTES', paths.ROOT / 'notes'))
_OPS = {'<=': operator.le, '>=': operator.ge, '<': operator.lt, '>': operator.gt, '==': operator.eq}
_FACT = re.compile(r'^\s*([\w.]+)\s+(?:(rank|rank_low|pct)\s+)?(<=|>=|==|<|>)\s*(-?[\d.]+)\s*$')
_META = re.compile(r'^\s*<!--(.*?)-->\s*$')


@dataclass
class Note:
    text: str = ''
    gw: int | None = None
    facts: list = field(default_factory=list)
    stale: list = field(default_factory=list)       # facts that no longer hold (filled by check)


def path(slug):
    return NOTES_DIR / f'{slug}.md'


def parse(md_text):
    """{part id: Note} from the Markdown of a notes file."""
    out, part, lines = {}, None, []

    def close():
        if part is None: return
        body = list(lines); gw, facts = None, []
        while body and not body[0].strip(): body.pop(0)
        if body and _META.match(body[0]):
            for kv in _META.match(body.pop(0)).group(1).split('|'):
                k, _, v = kv.partition(':'); k = k.strip().lower(); v = v.strip()
                if k == 'gw' and v: gw = int(re.sub(r'\D', '', v) or 0) or None
                if k == 'facts' and v: facts = [f.strip() for f in v.split(';') if f.strip()]
        out[part] = Note('\n'.join(body).strip(), gw, facts)

    for line in md_text.splitlines():
        m = re.match(r'^##\s+([\w-]+)\s*$', line)
        if m:
            close(); part, lines = m.group(1), []
        elif part is not None:
            lines.append(line)
    close()
    return out


def load(slug, extra=None):
    """Notes of a team ({} when the team has no notes file). extra: another notes file (e.g. the match notes of a frozen
    opponent report, notes/opponents/<file>.md) whose non-empty sections replace the team's own."""
    p = path(slug)
    out = parse(p.read_text(encoding='utf-8')) if p.exists() else {}
    if extra and Path(extra).exists():
        out.update({k: v for k, v in parse(Path(extra).read_text(encoding='utf-8')).items() if v.text})
    return out


def fact_value(fact, metrics, team):
    """(holds, current value text) of one fact against a team x metric table."""
    m = _FACT.match(fact)
    if not m: return None, f'unreadable fact {fact!r}'
    col, kind, op, thr = m.group(1), m.group(2), m.group(3), float(m.group(4))
    if col not in metrics.columns or team not in metrics.index: return None, f'{col}: not in the data'
    s = metrics[col].dropna()
    if kind == 'rank': v = int(s.rank(ascending=False, method='min')[team])
    elif kind == 'rank_low': v = int(s.rank(ascending=True, method='min')[team])
    elif kind == 'pct': v = round(float((s.rank(method='average')[team] - 1) / max(len(s) - 1, 1) * 100))
    else: v = round(float(s[team]), 3)
    return _OPS[op](v, thr), f'{col} {kind + " " if kind else ""}now {v}'


def check(notes, metrics, team):
    """Fill Note.stale for every note (facts that no longer hold, with their current value). Returns the notes."""
    for n in notes.values():
        n.stale = []
        for f in n.facts:
            ok, now = fact_value(f, metrics, team)
            if ok is not True: n.stale.append(f'{f} ({now})')
    return notes


def stale(notes):
    """[(part, fact text)] of the facts that no longer hold - for the weekly change report."""
    return [(p, f) for p, n in notes.items() for f in n.stale]


def template(team_name, parts):
    """Empty notes file for a team: one section per part id."""
    return f'# {team_name}\n\n' + ''.join(f'## {p}\n<!-- gw: | facts: -->\n\n' for p in parts)
