/* Team Analysis · tailored opponent report builder (builder.html?r=frozen/<league>/<season>/<file>).
 * Starts from the frozen next-opponent report: the analyst writes a game plan, picks the report sections and adds pitch
 * diagrams from the club page (maps.js), then prints the result or saves it as a PDF. Everything stays in this browser
 * (draft kept in localStorage, export / import as a .json file); nothing is uploaded or published. */
initShell('mop', '../');
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
let IDX = null, DATA = null, cur = null, BASE = '', TREE = [], st = null, MAN = null, SUGG = [], SHOW_ALL = false;
const DEFS = Object.fromEntries(SECTIONS.flatMap(s => s[2]).flatMap(p => Array.isArray(p[0]) ? p : [p]).map(p => [p[0], p]));
const N_POINTS = 5;

async function getJSON(u) { const r = await fetch(u); if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); }
const store = {
  key: () => 'mop-builder:' + st.r,
  save() { try { localStorage.setItem(this.key(), JSON.stringify(st)); $('saved').textContent = 'Draft saved in this browser · ' + new Date().toLocaleTimeString(); } catch (e) { $('saved').textContent = 'Draft not saved (browser storage unavailable) - use Export'; } },
  load(r) { try { return JSON.parse(localStorage.getItem('mop-builder:' + r) || 'null'); } catch (e) { return null; } },
};
let saveT = null; const changed = () => { clearTimeout(saveT); saveT = setTimeout(() => store.save(), 400); };

/* ---------- report outline from the frozen report's HTML */
function outline(doc) {
  const txt = el => el ? el.textContent.replace(/\s+/g, ' ').trim() : '';
  const out = [];
  doc.querySelectorAll('main > section.part, body section.part').forEach(p => {
    if (out.some(x => x.id === p.id)) return;
    const node = { id: p.id, title: txt(p.querySelector('h2')).replace(/^\d+\s*/, ''), kids: [] };
    p.querySelectorAll(':scope > section[id]').forEach(s => {
      if (s.id.endsWith('-notes') || s.id.endsWith('-glossary')) return;
      if (s.classList.contains('chapter')) {
        const ch = { id: s.id, title: txt(s.querySelector('summary h3, h3')).replace(/^[\d.]+\s*/, ''), kids: [] };
        s.querySelectorAll('section[id]').forEach(q => { if (!q.id.endsWith('-glossary')) ch.kids.push({ id: q.id, title: txt(q.querySelector('h4')) || q.id }); });
        node.kids.push(ch);
      } else node.kids.push({ id: s.id, title: txt(s.querySelector('h4')) || s.id });
    });
    if (node.kids.length || p.id === 'xi') out.push(node);
  });
  return out;
}
/* ---------- suggested key points: the frozen report's own findings, most extreme league ranks first
 * Weaknesses of the opponent -> 'Exploit', strengths -> 'Watch out', league-context lines with a top-3 rank -> 'Context' */
const RANK = /(?:(\d+)(st|nd|rd|th) )?(highest|lowest|most|fewest|best|worst) of (\d+)/g;
/* findings -> short, actionable lines for staff and players: [pattern, their weakness / low rank, their strength / high
 * rank]. For Exploit / Watch out the group decides; for Context the first rank's direction (highest, most = high). */
const INSIGHT = [
  [/^Ball leaves the own third with control/, 'They struggle to play out of their own third with control', 'They play out of their own third with control'],
  [/^Controlled exit in/, 'They struggle to play out of their own third with control', 'They play out of their own third with control'],
  [/^Short build-up play loses the ball/, 'They give the ball away in short build-up play', 'They rarely give the ball away in short build-up play'],
  [/^After a build-up loss the opponents reach/, 'They concede after build-up turnovers', 'Their build-up turnovers rarely cost them'],
  [/^After a middle-third loss the opponents reach/, 'They concede after losing the ball in midfield', 'Losing the ball in midfield rarely costs them'],
  [/^\d+% of episodes are lost/, 'They often lose the ball while progressing through midfield', 'They keep the ball while progressing through midfield'],
  [/^Open-play xG per 100 episodes/, 'Their midfield possessions rarely turn into chances', 'Their midfield possessions turn into chances'],
  [/progressive passes per match/, 'They rarely play forward through midfield', 'They move the ball forward through midfield'],
  [/enter the final third( with control)?/, 'They struggle to reach the final third', 'They reach the final third easily'],
  [/reach the box .* produce a shot/, 'Their final-third attacks rarely get into the box', 'Their final-third attacks get into the box'],
  [/^Open-play xG from settled attacks/, 'Little threat from settled attacks', 'Dangerous in settled attacks'],
  [/open-play shots per match from settled attacks/, 'Few shots from settled attacks', 'Many shots from settled attacks'],
  [/^Within 10 s:/, 'Slow to turn regains into attacks', 'Quick to turn regains into attacks'],
  [/^Transition xG/, 'Counters are a small part of their threat', 'Counters are a big part of their threat'],
  [/episodes go back to the own third/, 'They rarely recycle back to their own third', 'They often recycle back to their own third'],
  [/regains per match after a middle-third spell/, 'They rarely win the ball back in midfield', 'They win the ball back in midfield a lot'],
  [/of transition shots from inside the box/, 'Their counters end in long-range shots', 'Their counters end in shots inside the box'],
  [/m gained towards goal in the first 5 s/, 'They slow down after winning the ball', 'They go forward fast after winning the ball'],
  [/^First action progressive after/, 'They rarely play forward straight after a regain', 'They play forward straight after a regain'],
  [/^Fouls:/, 'They rarely foul', 'They foul a lot'],
  [/^Open-play shots conceded in organised defence/, 'Hard to create shots against their set defence', 'Their set defence concedes shots'],
  [/^Organised defence concedes/, 'Their set defence concedes little', 'Their set defence concedes chances'],
  [/^Per \d+ opponent touches: .*tackles/, 'Passive without the ball', 'Aggressive ball winners (tackles, interceptions)'],
  [/^Pressing intensity: PPDA/, 'They press intensely', 'They rarely press'],
  [/^Open-play regains per match/, 'They win the ball back less than most', 'They win the ball back a lot'],
  [/^Average regain height/, 'They win the ball back deep', 'They win the ball back high'],
  [/^Crosses: [\d.]+ per match/, 'Opponents rarely cross against them', 'Opponents cross a lot against them'],
  [/^xG per shot conceded/, 'They only allow low-quality shots', 'They allow high-quality shots'],
  [/^Defensive ground duels won/, 'They lose ground duels', 'Strong in ground duels'],
  [/^Aerial duels won/, 'Weak in the air', 'Strong in the air'],
  [/taken from outside the box/, 'They work the ball close before shooting', 'They shoot a lot from distance'],
  [/box entries per match/, 'They rarely get into the box', 'They get into the box a lot'],
  [/% of shots on target/, 'Poor shooting accuracy', 'Accurate shooters'],
  [/goal kicks; .* end in the own third/, 'They go long from goal kicks', 'They play goal kicks short'],
  [/of the long ones reach a teammate/, 'Their long balls rarely find a teammate', 'Their long balls find a teammate'],
  [/of last-third touches in Zone 14/, 'They rarely use Zone 14', 'They play through Zone 14'],
  [/short-play losses per match .* lost long balls/, 'Secure in possession', 'Loose in possession'],
  [/middle-third losses per match/, 'Secure in possession in midfield', 'They give the ball away in midfield'],
  [/^Opponents' build-up passes are long balls/, 'Opponents build up short against them', 'They force opponents to go long'],
  [/opponents get out of their own third in/, 'Opponents struggle to play out against them', 'Opponents play out easily against them'],
  [/spells end with .* winning the ball/, 'They rarely win the ball from opponents\' build-up', 'They win the ball from opponents\' build-up'],
  [/^Opponents (have|get from) /, 'Opponents rarely get into their third', 'Opponents get into their third a lot'],
];
const rankText = m => (m[1] ? `${m[1]}${m[2]} ` : '') + m[3];
function insight(text, kind) {
  let ms = [...text.matchAll(RANK)]; if (!ms.length) return null;
  if (kind === 'Context') ms = ms.slice().sort((a, b) => (a[1] ? +a[1] : 1) - (b[1] ? +b[1] : 1));   // the extreme rank leads
  const hi = ['highest', 'most', 'best'].includes(ms[0][3]);
  const rule = INSIGHT.find(([re]) => re.test(text));
  if (rule) return `${kind === 'Exploit' ? rule[1] : kind === 'Watch out' ? rule[2] : hi ? rule[2] : rule[1]} (${rankText(ms[0])})`;
  // no rule: the clause that carries the extreme rank, with the finding's label ('Entry method: long pass 18%')
  const at = text.lastIndexOf('(', ms[0].index), before = text.slice(0, at);
  let clause = before.slice(Math.max(before.lastIndexOf(', '), before.lastIndexOf('; '), before.lastIndexOf(': ')) + 2).trim();
  const label = /^([^:(]{3,40}):/.exec(text);
  if (label && !before.startsWith(clause)) clause = `${label[1]}: ${clause}`;
  return `${clause.charAt(0).toUpperCase() + clause.slice(1)} (${rankText(ms[0])})`;
}
function suggestions(doc) {
  const out = [], seen = new Set();
  doc.querySelectorAll('section[id]').forEach(sec => {
    if (sec.id.endsWith('-glossary') || sec.id.endsWith('-notes')) return;
    const chap = sec.closest('section.chapter'), part = sec.closest('section.part');
    const where = (chap ? chap.querySelector('h3') : part && part.querySelector('h2'))?.textContent.replace(/^[\d.\s]+/, '').trim() || '';
    sec.querySelectorAll(':scope > .findings, :scope > details > .findings').forEach(f => {
      let group = 'Context';
      [...f.children].forEach(el => {
        if (el.classList.contains('fgroup')) { group = el.textContent.trim(); return; }
        if (el.tagName !== 'UL') return;
        el.querySelectorAll(':scope > li').forEach(li => {
          const c = li.cloneNode(true); c.querySelectorAll('ul').forEach(u => u.remove());
          const text = c.textContent.replace(/\s+/g, ' ').trim().replace(/:$/, '');
          if (!text || seen.has(text) || text.length > 260 || / have \d+ [\w -]+ in \d+ matches/.test(text)) return;   // volume lines
          const ranks = [...text.matchAll(RANK)].map(m => m[1] ? +m[1] : 1); if (!ranks.length) return;
          const best = Math.min(...ranks), n = +[...text.matchAll(RANK)][0][4];
          const kind = /^weakness/i.test(group) ? 'Exploit' : /^strength/i.test(group) ? 'Watch out' : 'Context';
          if (kind === 'Context' && best > 3) return;
          const sig = [...text.matchAll(/\d+(?:st|nd|rd|th) \w+ of \d+; league (?:avg )?[\d.]+/g)].map(m => m[0].replace('avg ', ''));
          if (sig.some(x => seen.has(x))) return;                // same number already suggested in another line
          seen.add(text); sig.forEach(x => seen.add(x)); out.push({ kind, where, text, best, n, short: insight(text, kind) });
        });
      });
    });
  });
  const order = { 'Exploit': 0, 'Watch out': 1, 'Context': 2 };
  return out.sort((a, b) => a.best - b.best || order[a.kind] - order[b.kind]);
}
function picks() {                                      // a balanced first five: 2 exploit, 2 watch out, 1 context
  const take = (k, n) => SUGG.filter(x => x.kind === k).slice(0, n);
  const first = [...take('Exploit', 2), ...take('Watch out', 2), ...take('Context', 1)];
  return [...first, ...SUGG.filter(x => !first.includes(x))];
}
const leaves = n => n.kids && n.kids.length ? n.kids.flatMap(leaves) : [n.id];

/* ---------- state */
function fresh(r) {
  const secs = {}; TREE.forEach(n => leaves(n).forEach(id => secs[id] = true));
  return { r, v: 1, title: `Game plan vs ${MAN.name}`, points: Array(N_POINTS).fill(''), text: '', secs, notes: true, glossary: false,
    maps: {}, built: null };
}

/* ---------- step 1: match */
function stepMatch() {
  const L = IDX.leagues.find(x => x.key === IDX.home.league), fz = (L && L.reports || []).filter(x => x.kind === 'frozen');
  $('s-match').innerHTML = fz.length ? `<select id="rsel">${fz.map(x => { const r = new URLSearchParams(x.href.split('?')[1]).get('r'); const m = /before (.*?) \((.+?), (\d{4}-\d\d-\d\d)\)/.exec(x.note || ''); return `<option value="${r}">${esc(x.team)}${m ? ` · ${esc(m[2])}, ${new Date(m[3]).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}` : ''}</option>`; }).join('')}</select>
    <p class="b-note">${esc(MAN.note)}</p>
    <p class="b-note">The builder starts from this frozen report: numbers as they were before the match, with the match notes written in <code>notes/opponents/</code>. Pitch diagrams come from the club page (latest data: the same matches until this game is played).</p>`
    : '<p>No frozen next-opponent report yet. Run <code>scripts/weekly_update.py</code>.</p>';
  const s = $('rsel'); if (s) { s.value = st.r; s.onchange = () => { location.search = '?r=' + s.value; }; }
}

/* ---------- step 2: game plan */
function stepPlan() {
  $('s-plan').innerHTML = `<label class="b-lab">Title<input id="gp-title" value="${esc(st.title)}"></label>
    <div class="b-lab">Key points <span class="b-note">(3 to 5, one line each)</span></div>
    <ol class="gp-points">${st.points.map((p, i) => `<li><textarea rows="2" data-i="${i}" placeholder="${['e.g. Press their left centre-back: weakest passer in the first line', 'e.g. They lose the ball after short goal kicks: force them long', 'e.g. Protect the right half-space against their left wing-back', '', ''][i]}">${esc(p)}</textarea></li>`).join('')}</ol>
    <label class="b-lab">Notes <span class="b-note">(optional, shown under the key points)</span><textarea id="gp-text" rows="4">${esc(st.text)}</textarea></label>
    ${SUGG.length ? `<div class="b-sugg"><div class="b-lab">Suggested from the report <span class="b-note">(${esc(MAN.name)}'s findings with the most extreme league ranks · Exploit = their weakness, Watch out = their strength, Context = top-3 league rank) · bold = the line that goes into the key point, below it the report's finding · click Use to copy into the first empty key point, then edit</span></div>
      <ul>${picks().slice(0, SHOW_ALL ? 40 : 8).map((x, i) => `<li><span class="sg sg-${x.kind.replace(' ', '').toLowerCase()}">${x.kind}</span><span class="sg-w">${esc(x.where)}</span><span class="sg-t"><b>${esc(x.short)}</b><small>${esc(x.text)}</small></span>${st.points.some(p => p === x.short || p.includes(x.text)) ? '<button type="button" disabled>Added</button>' : `<button type="button" data-s="${i}">Use</button>`}</li>`).join('')}</ul>
      <button type="button" class="b-more" id="sg-more">${SHOW_ALL ? 'Show fewer' : `Show more (${SUGG.length})`}</button>
      <button type="button" class="b-more" id="sg-fill">Fill empty key points with the top suggestions</button></div>` : ''}`;
  $('gp-title').oninput = e => { st.title = e.target.value; changed(); };
  $('gp-text').oninput = e => { st.text = e.target.value; changed(); };
  $('s-plan').querySelectorAll('.gp-points textarea').forEach(el => el.oninput = e => { st.points[+e.target.dataset.i] = e.target.value; changed(); });
  const use = x => { const i = st.points.findIndex(p => !p.trim()); if (i < 0) { alert('All five key points are filled: clear one first.'); return false; }
    st.points[i] = x.short; return true; };
  $('s-plan').querySelectorAll('[data-s]').forEach(b => b.onclick = () => { if (use(picks()[+b.dataset.s])) { changed(); stepPlan(); } });
  if ($('sg-more')) $('sg-more').onclick = () => { SHOW_ALL = !SHOW_ALL; stepPlan(); };
  if ($('sg-fill')) $('sg-fill').onclick = () => { const used = new Set(st.points); for (const x of picks()) { if (!st.points.some(p => !p.trim())) break;
    if (!used.has(x.short)) use(x); } changed(); stepPlan(); };
}

/* ---------- step 3: sections */
function stepSections() {
  const box = n => {
    const ids = leaves(n), on = ids.filter(id => st.secs[id]).length;
    const state = on === ids.length ? 'checked' : on ? 'data-mixed="1"' : '';
    return `<li><label><input type="checkbox" data-ids="${ids.join(' ')}" ${state}> ${esc(n.title)}</label>${n.kids && n.kids.length ? `<ul>${n.kids.map(box).join('')}</ul>` : ''}</li>`;
  };
  $('s-secs').innerHTML = `<div class="b-quick"><button data-q="all">All</button><button data-q="league">League context only</button><button data-q="none">None</button></div>
    <ul class="b-tree">${TREE.map(box).join('')}</ul>
    <label class="b-opt"><input type="checkbox" id="o-notes" ${st.notes ? 'checked' : ''}> Analyst notes of each part (from the match notes file)</label>
    <label class="b-opt"><input type="checkbox" id="o-gloss" ${st.glossary ? 'checked' : ''}> Glossaries</label>`;
  $('s-secs').querySelectorAll('input[data-mixed]').forEach(x => x.indeterminate = true);
  $('s-secs').querySelectorAll('input[data-ids]').forEach(x => x.onchange = e => {
    e.target.dataset.ids.split(' ').forEach(id => st.secs[id] = e.target.checked); changed(); stepSections(); });
  $('s-secs').querySelectorAll('[data-q]').forEach(b => b.onclick = () => {
    const q = b.dataset.q; Object.keys(st.secs).forEach(id => st.secs[id] = q === 'all' || (q === 'league' && (id.endsWith('-league') || id === 'xi'))); changed(); stepSections(); });
  $('o-notes').onchange = e => { st.notes = e.target.checked; changed(); };
  $('o-gloss').onchange = e => { st.glossary = e.target.checked; changed(); };
}

/* ---------- step 4: pitch diagrams (maps.js) */
function mapState(k) { return st.maps[k] || (st.maps[k] = { on: false, mode: 'team', zoom: null, note: '' }); }
function renderPanel(k) {
  const m = mapState(k), save = mapMode; mapMode = m.mode; ZOOM[k] = m.zoom;
  const html = panel(DATA.teams[cur], ...DEFS[k]); mapMode = save; return html;
}
function card(k) {
  const m = mapState(k);
  return `<div class="b-map${m.on ? ' on' : ''}" id="bm-${k}">
    <div class="b-maphead"><label><input type="checkbox" data-k="${k}" ${m.on ? 'checked' : ''}> Include</label>
      <span class="seg"><button data-mode="team" data-k="${k}" class="${m.mode === 'team' ? 'on' : ''}">Team</button><button data-mode="diff" data-k="${k}" class="${m.mode === 'diff' ? 'on' : ''}">vs league</button></span></div>
    ${renderPanel(k)}
    ${m.on ? `<textarea data-note="${k}" rows="2" placeholder="Comment for the report (optional)">${esc(m.note)}</textarea>` : ''}</div>`;
}
function bindCard(k) {
  const el = $('bm-' + k);
  el.querySelector('input[data-k]').onchange = e => { mapState(k).on = e.target.checked; changed(); redraw(k); };
  el.querySelectorAll('button[data-mode]').forEach(b => b.onclick = async () => { mapState(k).mode = b.dataset.mode; if (mapState(k).zoom) await loadFine(); changed(); redraw(k); });
  const t = el.querySelector('textarea'); if (t) t.oninput = e => { mapState(k).note = e.target.value; changed(); };
}
function redraw(k) { $('bm-' + k).outerHTML = card(k); bindCard(k); }
async function zoomTo(k, i, j) { if (i !== undefined) await loadFine(); mapState(k).zoom = i === undefined ? null : [i, j]; changed(); redraw(k); }
async function loadFine() {
  if (!DATA.league_fine) { const L = await getJSON(BASE + 'league.fine.json'); DATA.league_fine = Object.fromEntries(Object.entries(L).map(([k, f]) => [k, deq(f)])); }
  if (!FINEDATA[cur]) FINEDATA[cur] = await getJSON(BASE + 'clubs/' + DATA.teams[cur].slug + '.fine.json');
}
async function stepMaps() {
  if (Object.values(st.maps).some(m => m.zoom)) await loadFine();
  $('s-maps').innerHTML = SECTIONS.map(([name, , ps]) => `<h3 class="b-h3">${name}</h3><div class="b-maps">${ps.flatMap(p => Array.isArray(p[0]) ? p : [p]).map(p => card(p[0])).join('')}</div>`).join('')
    + `<p class="b-note">Click a zone to zoom in (the zoomed view goes into the report); click the zoomed pitch to zoom out. Diagrams use the club page's data: ${esc(DATA.status)}.</p>`;
  Object.keys(DEFS).forEach(bindCard);
}

/* ---------- step 5: assemble in the preview frame, print */
function gamePlanHTML() {
  const pts = st.points.map(p => p.trim()).filter(Boolean), m = MAN.match;
  return `<section class="part" id="game-plan"><div class="gp-kicker">Tailored opponent report · prepared ${new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}</div>
    <h2>${esc(st.title || 'Game plan')}</h2><div class="gp-match">${esc(m)}</div>
    ${pts.length ? `<ol class="gp-list">${pts.map(p => `<li>${esc(p)}</li>`).join('')}</ol>` : '<p class="gp-empty">No key points written.</p>'}
    ${st.text.trim() ? `<div class="gp-text">${st.text.trim().split(/\n{2,}/).map(p => `<p>${esc(p).replace(/\n/g, '<br>')}</p>`).join('')}</div>` : ''}
    <div class="gp-contents"><b>In this report</b><ul>${contentsList().map(x => `<li>${esc(x)}</li>`).join('')}</ul></div></section>`;
}
function contentsList() {
  const out = [];
  TREE.forEach(n => { const on = leaves(n).filter(id => st.secs[id]).length; if (on) out.push(n.title + (on < leaves(n).length ? ' (selected sections)' : '')); });
  const nm = Object.values(st.maps).filter(m => m.on).length; if (nm) out.push(`Pitch diagrams (${nm})`);
  return out;
}
const PRINT_CSS = `
  main > nav, nav .toc, .no-print { display: none !important; }
  #game-plan { border-top: 6px solid #000; padding-top: 18px; }
  #game-plan h2 { font-size: 34px; margin: 6px 0 4px; }
  .gp-kicker { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: #8a8a93; }
  .gp-match { color: #4a4a52; margin-bottom: 18px; }
  .gp-list { font-size: 17px; line-height: 1.45; padding-left: 26px; } .gp-list li { margin: 0 0 10px; padding-left: 4px; }
  .gp-list li::marker { font-weight: 800; color: #fe6e3b; }
  .gp-text { border-left: 4px solid #fe6e3b; padding: 2px 0 2px 14px; margin: 18px 0; }
  .gp-contents { margin-top: 26px; font-size: 13px; color: #4a4a52; } .gp-contents ul { margin: 6px 0 0; padding-left: 18px; }
  #bld-maps { background: #fff !important; padding: 0 !important; } #bld-maps .zinfo a { display: none; }
  summary::-webkit-details-marker { display: none; } summary::marker { content: ''; }
  #bld-maps .b-print { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px 26px; }
  #bld-maps .b-pm { break-inside: avoid; } #bld-maps .b-pm .map { max-width: none; }
  #bld-maps .b-pm .map svg { max-height: 118mm; }
  #bld-maps .b-pm .pnote { font-size: 12.5px; margin-top: 6px; border-left: 3px solid #fe6e3b; padding-left: 8px; }
  @media print {
    @page { size: A4; margin: 12mm; }
    body { background: #fff !important; }
    section.part { break-before: page; }
    #game-plan { break-before: avoid; break-after: page; }
    main > header { break-after: avoid; }
    .plotly-graph-div, .fig { break-inside: avoid; }
    details > summary { list-style: none; }
  }`;
async function assemble() {
  const fr = $('pv'); $('pv-status').textContent = 'Building the preview…'; $('b-print').disabled = true;
  await new Promise(res => { fr.onload = res; fr.src = `reports/${st.r}.html`; });
  const d = fr.contentDocument, w = fr.contentWindow;
  const wait = async () => { for (let i = 0; i < 100 && !(w.Plotly && d.querySelectorAll('.plotly-graph-div .main-svg').length); i++) await new Promise(r => setTimeout(r, 100)); };
  await wait();
  TREE.forEach(n => leaves(n).forEach(id => { if (!st.secs[id]) d.getElementById(id)?.remove(); }));
  TREE.forEach(n => (n.kids || []).forEach(ch => { if (ch.kids && ch.kids.length && !ch.kids.some(q => st.secs[q.id])) d.getElementById(ch.id)?.remove(); }));
  d.querySelectorAll('section[id$="-glossary"]').forEach(x => { if (!st.glossary) x.remove(); });
  d.querySelectorAll('section[id$="-notes"]').forEach(x => { if (!st.notes || x.querySelector('.notes.empty')) x.remove(); });
  d.querySelectorAll('section.part').forEach(p => { if (p.id !== 'xi' && !p.querySelector(':scope > section[id]')) p.remove(); });
  d.querySelectorAll('details').forEach(x => x.open = true);
  const css = await (await fetch('club.css')).text();
  const style = d.createElement('style'); style.textContent = css.replace(/#mopc/g, '#bld-maps') + PRINT_CSS; d.head.appendChild(style);
  const header = d.querySelector('main > header');
  (header || d.querySelector('main').firstChild).insertAdjacentHTML(header ? 'afterend' : 'beforebegin', gamePlanHTML());
  const on = Object.keys(DEFS).filter(k => mapState(k).on);
  if (on.length) {
    if (on.some(k => mapState(k).zoom)) await loadFine();
    d.querySelector('main').insertAdjacentHTML('beforeend', `<section class="part" id="bld-maps-part"><h2>Pitch diagrams</h2>
      <p style="color:#4a4a52;font-size:13px">${esc(DATA.teams[cur].name)} · ${esc(DATA.league_name)} ${esc(DATA.season_label)} · data to ${esc(DATA.status)} · attacking upwards</p>
      <div id="bld-maps"><div class="b-print">${on.map(k => `<div class="b-pm">${renderPanel(k).replace(/ onclick="[^"]*"/g, '')}${mapState(k).note.trim() ? `<div class="pnote">${esc(mapState(k).note.trim())}</div>` : ''}</div>`).join('')}</div></div></section>`);
  }
  if (w.Plotly) d.querySelectorAll('.plotly-graph-div').forEach(g => { try { w.Plotly.Plots.resize(g); } catch (e) { } });
  fr.style.height = '80vh';
  $('pv-status').textContent = `Preview ready · ${contentsList().join(' · ')}`; $('b-print').disabled = false;
  st.built = new Date().toISOString(); changed();
}

/* ---------- export / import */
function exportJSON() {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([JSON.stringify(st, null, 1)], { type: 'application/json' }));
  a.download = st.r.split('/').pop() + '_game-plan.json'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function importJSON(file) {
  const rd = new FileReader(); rd.onload = () => { try { const x = JSON.parse(rd.result); if (x.r !== st.r) throw new Error('this file is for ' + x.r); st = Object.assign(fresh(st.r), x); store.save(); renderAll(); } catch (e) { alert('Could not import: ' + e.message); } };
  rd.readAsText(file);
}

function renderAll() { stepMatch(); stepPlan(); stepSections(); stepMaps(); }

async function boot() {
  IDX = await getJSON('data/index.json'); mopMenu('builder', '../', IDX);
  const L = IDX.leagues.find(x => x.key === IDX.home.league), fz = (L && L.reports || []).filter(x => x.kind === 'frozen');
  let r = new URLSearchParams(location.search).get('r');
  if (!r && fz.length) r = new URLSearchParams(fz[0].href.split('?')[1]).get('r');
  if (!r || !/^frozen\/[a-z0-9_-]+\/[a-z0-9_-]+\/[a-z0-9_-]+$/.test(r)) { $('s-match').innerHTML = '<p>No frozen next-opponent report yet. Run <code>scripts/weekly_update.py</code>.</p>'; return; }
  const [, lg, se, stem] = r.split('/'), slug = stem.replace(/_before_[a-z0-9-]+$/, '');
  const rep = fz.find(x => x.href.endsWith(r)) || {};
  MAN = { name: rep.team || slug, note: rep.note || '', match: (rep.note || '').replace(/^Next opponent · built before /, '').replace(/ · data to .*$/, '') };
  BASE = `data/${lg}/${se}/`; DATA = await getJSON(BASE + 'league.json');
  cur = Object.keys(DATA.teams).find(k => DATA.teams[k].slug === slug);
  Object.assign(DATA.teams[cur], await getJSON(BASE + 'clubs/' + slug + '.json'));
  document.body.style.setProperty('--club', DATA.teams[cur].col || '#000');
  $('b-title').textContent = DATA.teams[cur].name; $('b-logo').src = DATA.teams[cur].logo;
  $('b-sub').innerHTML = `<span>Tailored opponent report</span><span>${esc(MAN.match)}</span><span>Private: everything stays in this browser</span>`;
  const html = await (await fetch(`reports/${r}.html`)).text();
  const rdoc = new DOMParser().parseFromString(html, 'text/html'); TREE = outline(rdoc); SUGG = suggestions(rdoc);
  st = Object.assign(fresh(r), store.load(r) || {});
  renderAll();
  $('b-build').onclick = assemble;
  $('b-print').onclick = () => { const w = $('pv').contentWindow; w.focus(); w.print(); };
  $('b-export').onclick = exportJSON;
  $('b-import').onchange = e => e.target.files[0] && importJSON(e.target.files[0]);
  $('b-reset').onclick = () => { if (confirm('Clear this draft and start again from the frozen report?')) { st = fresh(r); store.save(); renderAll(); } };
}
boot().catch(e => { $('s-match').innerHTML = `<div class="warn">Could not load the builder (${esc(e.message)}). Serve the site over http (GitHub Pages or <code>python3 -m http.server</code>).</div>`; });
