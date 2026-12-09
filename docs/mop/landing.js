/* Model of Play landing page: the home club first, then every league's clubs. Data: docs/mop/data (scripts/build_site.py). */
initShell('mop');
const $ = id => document.getElementById(id);
const M = 'mop/';
let IDX = null, LG = null;

function clubHref(L, slug) { return `${M}club.html#${L.key}/${L.season}/${slug}`; }

function home(L, t) {
  const live = L.reports.find(r => r.kind === 'live'), next = L.reports.find(r => r.kind === 'frozen');
  $('home-card').innerHTML = `
    <div class="who"><img src="${M}${t.logo}" alt=""><div><b>${t.name}</b><span>${L.name} ${L.season_label} · data to ${L.status}</span></div></div>
    <div class="home-stats">
      <div><b>${t.rank}<small style="font-size:18px;color:var(--muted)">/${L.n_teams}</small></b><span>League position</span></div>
      <div><b>${t.pts}</b><span>Points · ${t.rec}</span></div>
      <div><b>${t.gd > 0 ? '+' : ''}${t.gd}</b><span>Goal difference</span></div>
      <div><b>${t.season.xg.toFixed(2)}</b><span>xG per match</span></div>
    </div>
    <div class="home-line"><small>Style in one line</small>${oneLine(t)}<div class="sprof">${styleProfile(t)}</div></div>
    <p style="font-size:12.5px;color:var(--muted);margin-top:10px">Every dimension as a league percentile in five bands (very low below 20, very high from 80)</p>`;
  const go = [];
  if (live) go.push(`<a class="go" href="${M}${live.href}"><img src="${M}${t.logo}" alt=""><div><span class="badge live">Live</span><b>Full report</b><span>${live.note}</span></div><i>→</i></a>`);
  go.push(`<a class="go" href="${clubHref(L, t.slug)}"><img src="${M}${t.logo}" alt=""><div><b>Club page</b><span>Style, roster, matches, metrics and pitch maps</span></div><i>→</i></a>`);
  if (next) go.push(`<a class="go" href="${M}${next.href}"><img src="${M}${next.logo}" alt=""><div><span class="badge progress">Next opponent</span><b>${next.team}</b><span>${(/before (.*?) \(GW(\d+), (\d{4}-\d\d-\d\d)\)/.exec(next.note) || []).slice(1).length ? (([, m, w, d]) => `GW${w} · ${m} · ${new Date(d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })}`)(/before (.*?) \(GW(\d+), (\d{4}-\d\d-\d\d)\)/.exec(next.note)) : next.note}</span></div><i>→</i></a>`);
  if (next) go.push(`<a class="go" href="${M}builder.html?r=${new URLSearchParams(next.href.split('?')[1]).get('r')}"><img src="${M}${next.logo}" alt=""><div><b>Tailored report</b><span>Write a game plan, pick sections and pitch diagrams, print or save as PDF</span></div><i>→</i></a>`);
  $('go-list').innerHTML = go.join('');
}

function league(key) {
  const L = IDX.leagues.find(x => x.key === key) || IDX.leagues[0];
  LG = L.key;
  $('lg-tabs').querySelectorAll('button').forEach(b => { const on = b.dataset.k === LG; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
  $('lg-meta').textContent = `${L.country} · ${L.season_label} · data to ${L.status.split(' (')[0]} · ${L.n_teams} clubs, in table order`;
  $('crests').innerHTML = L.clubs.map(c => `<a href="${clubHref(L, c.slug)}"${L.key === IDX.home.league && c.slug === IDX.home.slug ? ' class="home"' : ''}>
    <span class="rk">${c.rank}</span><img src="${M}${c.logo}" alt="" loading="lazy"><span><b>${c.name}</b><small>${c.pts} pts</small></span></a>`).join('');
}

async function boot() {
  IDX = await (await fetch(`${M}data/index.json`)).json();
  mopMenu(location.hash === '#explore' ? 'explore' : 'home', '', IDX);
  const H = IDX.home, L = IDX.leagues.find(x => x.key === H.league);
  $('lg-tabs').innerHTML = IDX.leagues.map(x => `<button role="tab" data-k="${x.key}">${x.name}</button>`).join('');
  $('lg-tabs').onclick = e => { const b = e.target.closest('button'); if (b) league(b.dataset.k); };
  league(H.league);
  if (L) {
    const t = await (await fetch(`${M}data/${L.key}/${L.season}/clubs/${H.slug}.json`)).json();
    home(L, t);
    $('mop-sub').innerHTML = `<span>${IDX.leagues.length} leagues · ${IDX.leagues.reduce((s, x) => s + x.n_teams, 0)} clubs</span><span>Updated ${new Date(IDX.built).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}</span>`;
  }
  if (location.hash === '#explore') $('explore').scrollIntoView();
}
window.addEventListener('hashchange', () => IDX && mopMenu(location.hash === '#explore' ? 'explore' : 'home', '', IDX));
boot().catch(e => { $('home-card').innerHTML = `<p>Could not load the Team Analysis data (${e.message}). Serve the site over http (GitHub Pages or <code>python3 -m http.server</code>).</p>`; });
