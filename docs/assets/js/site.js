/* Squadra - shared site shell (header, footer, menu). Edit SITE / TABS to change the menu, labels and module status
 * on every page at once. Squadra: Italian for both "team" and "set square" - planning a squad like a technical drawing.
 */
const SITE = {
  title: 'Squadra',
  tagline: 'From playing model to squad decisions',
  season: 'Serie A 2026/27',
  dataThrough: 'Matchweek 14',
  updated: '9 Dec 2026',
  source: 'Opta event data via Scoresway',
};

/* status: 'live' | 'progress' | 'planned'; step: card of the decision pipeline on the home page */
const TABS = [
  { id: 'mop', label: 'Team Analysis', href: 'team-analysis.html', status: 'live', step: 1,
    blurb: 'How Inter play in every phase, every club of eight European leagues measured against its own league, ' +
      'frozen next-opponent reports and a builder for tailored, printable opponent reports.' },
  { id: 'squad', label: 'Squad Audit', href: 'squad-audit.html', status: 'planned', step: 2,
    blurb: 'Role fit, age curve, contracts and needs for every player in the current squad.' },
  { id: 'coach', label: 'Coach Audit', href: 'coach-audit.html', status: 'planned', step: 2,
    blurb: 'Results against expectation and style fit: retain the coach or replace them, and with what profile.' },
  { id: 'search', label: 'Candidate Search', href: 'candidate-search.html', status: 'planned', step: 3,
    blurb: 'Shrunk stats, similarity and role-fit scores to build a shortlist for each position.' },
  { id: 'roi', label: 'ROI Model', href: 'roi-model.html', status: 'planned', step: 3,
    blurb: 'Fee ranges, Monte Carlo resale, NPV and risk, then a squad optimiser under the wage cap.' },
  { id: 'blog', label: 'Blog', href: 'blog/index.html', status: 'live',
    blurb: 'Write-ups on the method, the findings and how the tool is built.' },
];

/* logo files (assets/img): squadra-logo.svg (navy on light), squadra-logo-light.svg (paper on dark),
 * squadra-mark.svg (the set square alone), squadra-favicon.svg. The set square is the 'a' of the wordmark. */
const LOGO_SRC = (dark = false) => `${ROOT}assets/img/squadra-logo${dark ? '-light' : ''}.svg`;

/* Pages in a subfolder (e.g. blog/) call initShell(id, '../') so menu links and images still resolve. */
let ROOT = '';

const STATUS_LABEL = { live: 'Live', progress: 'In progress', planned: 'Planned' };

function navLink(t, current) {
  const cur = t.id === current ? ' aria-current="page"' : '';
  return `<a class="nav-link" href="${ROOT}${t.href}"${cur}>${t.label}</a>`;
}

function renderHeader(current) {
  const el = document.getElementById('site-header');
  if (!el) return;
  const all = TABS.map(t => navLink(t, current)).join('');
  el.className = 'site-header';
  el.innerHTML = `
    <div class="bar">
      <a class="brand" href="${ROOT}index.html"><img src="${LOGO_SRC()}" alt="${SITE.title}"></a>
      <nav class="nav" aria-label="Primary">${all}</nav>
      <div class="stamp" title="Updated ${SITE.updated}">${SITE.season} · data to ${SITE.dataThrough}</div>
      <button class="burger" aria-label="Open menu" aria-expanded="false"><span></span><span></span><span></span></button>
    </div>
    <nav class="drawer" aria-label="Mobile">${`<a class="nav-link" href="${ROOT}index.html">Home</a>` + all}</nav>`;
  const burger = el.querySelector('.burger');
  burger.addEventListener('click', () => {
    const open = el.classList.toggle('open');
    burger.setAttribute('aria-expanded', open);
  });
}

function renderFooter() {
  const el = document.getElementById('site-footer');
  if (!el) return;
  const links = TABS.map(t => `<li><a href="${ROOT}${t.href}">${t.label}</a></li>`).join('');
  el.className = 'site-footer';
  el.innerHTML = `
    <div class="wrap footer-grid">
      <div class="footer-brand"><img src="${LOGO_SRC()}" alt="${SITE.title}"><span>${SITE.tagline}. <i>Squadra</i>: Italian for both <i>team</i> and <i>set square</i>.</span></div>
      <div><h4>Sections</h4><ul>${links}</ul></div>
      <div><h4>Data</h4><ul><li>${SITE.source}</li><li>${SITE.season}, data to ${SITE.dataThrough}</li><li>Every club is measured against its own league</li><li>No raw data files are published: the site shows derived metrics, with selected match events plotted for illustration.</li></ul></div>
    </div>
    <div class="wrap footer-legal">Club names, logos and player photos belong to their respective owners and are shown for
      non-commercial analysis only; no affiliation or endorsement is implied. Match data © Opta / Stats Perform, via
      Scoresway. · <a href="${ROOT}brand.html">Brand</a> · Prototype · Updated ${SITE.updated}</div>`;
}

function initShell(current, root = '') {
  ROOT = root;
  renderHeader(current);
  renderFooter();
}

/* Team Analysis sub-menu (its landing page, club pages, report viewer, builder). idx = docs/mop/data/index.json */
function mopMenu(active, root = '', idx = null) {
  const el = document.getElementById('mop-menu');
  if (!el) return;
  const L = idx && idx.leagues.find(x => x.key === idx.home.league);
  const rp = (L && L.reports) || [];
  const live = rp.find(r => r.kind === 'live'), next = rp.find(r => r.kind === 'frozen');
  const items = [
    ['home', `${root}team-analysis.html`, 'Inter'],
    ['explore', `${root}team-analysis.html#explore`, 'Explore clubs'],
    ['report', live && `${root}mop/${live.href}`, 'Inter full report'],
    ['next', next && `${root}mop/${next.href}`, next ? `Next opponent · ${next.team}` : 'Next opponent'],
    ['builder', next && `${root}mop/builder.html?r=${new URLSearchParams(next.href.split('?')[1]).get('r')}`, 'Tailored report'],
  ];
  el.innerHTML = items.map(([id, h, l]) => h
    ? `<a class="mop-tab${id === active ? ' on' : ''}" href="${h}"${id === active ? ' aria-current="page"' : ''}>${l}</a>`
    : `<span class="mop-tab off">${l}</span>`).join('');
}
