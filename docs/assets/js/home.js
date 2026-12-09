/* Squadra home page: the decision pipeline (cards link to the site's tabs) and live numbers from Team Analysis. */
initShell('home');
const $ = id => document.getElementById(id);
const tab = id => TABS.find(t => t.id === id);

const STEPS = [
  { title: 'Team Analysis', tabs: ['mop'],
    text: 'How teams play, phase by phase, measured against their own league.',
    feat: ['Inter\'s model of play: style, line-up and full report', 'Every club in eight European leagues: style, roster, pitch maps',
      'Next opponent frozen before each match', 'Tailored opponent report: game plan, sections, diagrams, PDF'],
    links: [['Inter', 'team-analysis.html'], ['Explore clubs', 'team-analysis.html#explore'], ['Report builder', 'mop/builder.html']] },
  { title: 'Requirements & audit', tabs: ['squad', 'coach'],
    text: 'Role templates with weighted KPIs from the model of play. The squad and the coach are audited against them.',
    feat: ['Role fit, age curve and contracts per player', 'Needs list for 2027/28', 'Coach: results against expectation and style fit'] },
  { title: 'Value & search', tabs: ['search', 'roi'],
    text: 'Find candidates who fit each role across leagues, then value them on fees, resale, NPV and risk.',
    feat: ['Shrunk stats and similarity across five seasons', 'Role-fit shortlist per position', 'Fee ranges, Monte Carlo resale, NPV'] },
  { title: 'Decision & output', tabs: [], extra: [['Squad builder', 'planned']],
    text: 'Optimise fit per euro under the wage cap with a balance of at least zero, then build the evidence report.',
    feat: ['Squad optimiser under the wage cap', 'Scenario comparison', 'Evidence report for the board'] },
];

$('pipeline-steps').innerHTML = STEPS.map((s, i) => {
  const mods = s.tabs.map(tab), live = mods.some(t => t.status === 'live');
  const links = live
    ? `<a class="mod primary" href="${mods[0].href}">Open ${mods[0].label}<span>→</span></a>` +
      (s.links || []).map(([l, h]) => `<a class="mod" href="${h}">${l}<span>→</span></a>`).join('')
    : mods.map(t => `<a class="mod" href="${t.href}">${t.label}<span class="badge ${t.status}">${STATUS_LABEL[t.status]}</span></a>`).join('')
      + (s.extra || []).map(([m, st]) => `<span class="mod static">${m}<span class="badge ${st}">${STATUS_LABEL[st]}</span></span>`).join('');
  return `<div class="step${live ? ' active' : ''}">
    <div class="n">STEP 0${i + 1}${live ? ' · LIVE' : ''}</div><h3>${s.title}</h3><p>${s.text}</p>
    ${s.feat ? `<ul class="feat">${s.feat.map(f => `<li>${f}</li>`).join('')}</ul>` : ''}
    <div class="mods">${links}</div>${i < STEPS.length - 1 ? '<i class="arrow"></i>' : ''}</div>`;
}).join('');

/* live numbers (Team Analysis data); falls back to the site stamp */
const meta = (rows) => { $('hero-meta').innerHTML = rows.map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join(''); };
const live = TABS.filter(t => t.step && t.status === 'live').length, all = TABS.filter(t => t.step).length;
meta([[SITE.dataThrough.replace('Matchweek ', 'GW'), SITE.season], [`${live} / ${all}`, 'modules live']]);
fetch('mop/data/index.json').then(r => r.json()).then(idx => {
  const n = idx.leagues.reduce((a, x) => a + x.n_teams, 0), home = idx.leagues.find(x => x.key === idx.home.league);
  meta([[idx.leagues.length, 'leagues'], [n, 'clubs analysed'], [home ? home.status.split(' (')[0] : '', `${home ? home.name : ''} data`],
    [`${live} / ${all}`, 'modules live']]);
}).catch(() => {});

/* hero drawing: a pitch in plan view under a set square, with a few passing lines */
(function art() {
  const P = 'stroke="rgba(255,255,255,.28)" stroke-width="1.2" fill="none"';
  const pts = [[96, 300], [150, 238], [214, 262], [196, 176], [270, 150], [318, 96]];
  $('hero-art').innerHTML = `
    <g transform="translate(40 30)"><rect x="0" y="0" width="340" height="340" rx="6" ${P}/>
      <line x1="0" y1="170" x2="340" y2="170" ${P}/><circle cx="170" cy="170" r="44" ${P}/>
      <rect x="95" y="0" width="150" height="56" ${P}/><rect x="95" y="284" width="150" height="56" ${P}/></g>
    <path d="M60 86 L60 370 L380 370 Z M117.6 210.2 L117.6 300.4 L238.2 300.4 Z" fill="rgba(254,110,59,.18)" fill-rule="evenodd"
      stroke="#fe6e3b" stroke-width="2.2"/>
    ${[...Array(14)].map((_, i) => `<line x1="60" x2="${i % 4 ? 68 : 78}" y1="${106 + i * 19}" y2="${106 + i * 19}" stroke="#fe6e3b" stroke-width="1.4"/>`).join('')}
    <polyline points="${pts.map(p => p.join(',')).join(' ')}" fill="none" stroke="#fff" stroke-width="1.6" stroke-dasharray="5 5" opacity=".8"/>
    ${pts.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="${i === pts.length - 1 ? 8 : 6}" fill="${i === pts.length - 1 ? '#fe6e3b' : '#fff'}"/>`).join('')}`;
})();
