/* Squadra - page for a module that is not built yet (<body data-tab="squad|coach|search|roi">): what it will do, how it
 * connects to the other steps of the pipeline, and its status. */
const PIPELINE = [
  { title: 'Team Analysis', tabs: ['mop'] },
  { title: 'Requirements & audit', tabs: ['squad', 'coach'] },
  { title: 'Value & search', tabs: ['search', 'roi'] },
  { title: 'Decision & output', tabs: [] },
];
const DETAILS = {
  squad: {
    kicker: 'Requirements & audit',
    question: 'Which players fit the way we want to play, and where are the gaps for 2027/28?',
    plan: [['Role fit', 'Every player scored against the role templates built from Team Analysis.'],
      ['Age curve', 'Expected development or decline from age and minutes.'],
      ['Contracts', 'Contract length, wages and the window in which a sale still pays.'],
      ['Needs list', 'Which roles to strengthen, keep or sell for 2027/28.']],
    inputs: ['Team Analysis KPIs and role templates', 'Player-match table (event data)', 'Contracts and wages'],
    feeds: ['Candidate Search: the roles to fill', 'Decision: who stays, who goes'],
  },
  coach: {
    kicker: 'Requirements & audit',
    question: 'Does the coach get more out of the squad than expected, and does his style match the target model?',
    plan: [['Results vs expectation', 'xG and expected points over the coach\'s tenure.'],
      ['Style fit', 'His teams\' style against the club\'s target model of play.'],
      ['Scenario', 'Retain, or replace with a coach who brings a different style.'],
      ['Requirements', 'How each scenario changes what every position must do.']],
    inputs: ['Team Analysis style dimensions', 'Match results and xG', 'Coach history across leagues'],
    feeds: ['Squad Audit: the model players are judged against', 'Candidate Search: role templates per scenario'],
  },
  search: {
    kicker: 'Value & search',
    question: 'Who, across eight leagues and five seasons, fits each role we need to fill?',
    plan: [['First filter', 'Summary stats across all leagues and five seasons.'],
      ['Fair comparison', 'Shrunk per-90 stats so small samples do not dominate.'],
      ['Similarity and fit', 'Similarity and role-fit scores against each role template.'],
      ['Shortlist', 'A shortlist per position, checked against event data.']],
    inputs: ['Summary stats (tier 1)', 'Event data for the shortlist (tier 2)', 'Role templates and the needs list'],
    feeds: ['ROI Model: candidates to value', 'Decision: the options per position'],
  },
  roi: {
    kicker: 'Value & search',
    question: 'What is each candidate worth, and which combination gives the most fit per euro?',
    plan: [['Fee ranges', 'From comparable transfers by age, league and role.'],
      ['Resale', 'Monte Carlo resale value from age curves.'],
      ['NPV and risk', 'Net present value and downside per candidate.'],
      ['Optimiser', 'Role fit per euro under the wage cap, with a balance of at least zero.']],
    inputs: ['Candidate shortlist', 'Fees and age curves', 'Budget and wage cap'],
    feeds: ['Decision: the recommended squad and its evidence report'],
  },
};

/* line drawings in the set-square style, one per module (viewBox 0 0 320 240) */
const ART = {
  squad: () => `${pitchArt()}${[[160, 214], [70, 170], [130, 178], [190, 178], [250, 170], [95, 118], [160, 112], [225, 118],
    [110, 56], [160, 44], [210, 56]].map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="9" fill="${[3, 7].includes(i) ? 'var(--accent)' : '#fff'}"/>`).join('')}`,
  coach: () => `${pitchArt()}<path d="M80 180 C 120 120, 200 150, 230 70" fill="none" stroke="#fff" stroke-width="2" stroke-dasharray="6 6"/>
    <path d="M222 66 l14 2 -6 13" fill="none" stroke="#fff" stroke-width="2"/>${[[80, 180], [150, 140], [230, 70]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="9" fill="#fff"/>`).join('')}
    <circle cx="150" cy="140" r="20" fill="none" stroke="var(--accent)" stroke-width="2.5"/>`,
  search: () => `${pitchArt()}${[[70, 60], [110, 150], [200, 90], [250, 180], [150, 70], [90, 200], [230, 40]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="7" fill="rgba(255,255,255,.55)"/>`).join('')}
    <circle cx="190" cy="110" r="44" fill="rgba(254,110,59,.12)" stroke="var(--accent)" stroke-width="3"/><circle cx="200" cy="90" r="9" fill="var(--accent)"/>
    <line x1="222" y1="142" x2="262" y2="182" stroke="var(--accent)" stroke-width="7" stroke-linecap="round"/>`,
  roi: () => `<g stroke="rgba(255,255,255,.28)" stroke-width="1.2">${[60, 110, 160, 210].map(y => `<line x1="30" x2="300" y1="${y}" y2="${y}"/>`).join('')}</g>
    <polyline points="30,200 80,180 130,186 180,140 230,120 290,60" fill="none" stroke="#fff" stroke-width="2.4"/>
    <polygon points="30,210 30,200 80,180 130,186 180,140 230,120 290,60 290,210" fill="rgba(254,110,59,.14)"/>
    <circle cx="290" cy="60" r="9" fill="var(--accent)"/><text x="40" y="52" fill="var(--accent)" font-size="44" font-weight="800" font-family="Inter Tight, Inter, sans-serif">€</text>`,
};
function pitchArt() {
  return `<g fill="none" stroke="rgba(255,255,255,.28)" stroke-width="1.2"><rect x="20" y="10" width="280" height="220" rx="6"/>
    <line x1="20" y1="120" x2="300" y2="120"/><circle cx="160" cy="120" r="30"/><rect x="100" y="10" width="120" height="40"/><rect x="100" y="190" width="120" height="40"/></g>`;
}

const tab = TABS.find(t => t.id === document.body.dataset.tab);
initShell(tab.id);
document.title = `${tab.label} · ${SITE.title}`;
const d = DETAILS[tab.id] || { plan: [], inputs: [], feeds: [] };
const stepIdx = PIPELINE.findIndex(s => s.tabs.includes(tab.id));
const T = id => TABS.find(t => t.id === id);
const strip = PIPELINE.map((s, i) => {
  const t = s.tabs.map(T)[0], here = i === stepIdx;
  const inner = `<span class="ps-n">0${i + 1}</span><span class="ps-t">${s.title}</span>`;
  return t && !here ? `<a class="ps" href="${t.href}">${inner}</a>` : `<span class="ps${here ? ' on' : ''}">${inner}</span>`;
}).join('<i class="ps-sep"></i>');
const others = TABS.filter(t => t.id !== tab.id && t.step).map(t => `<a class="om" href="${t.href}">
    <span class="om-step">Step 0${t.step}</span><b>${t.label}</b><p>${t.blurb}</p><span class="badge ${t.status}">${STATUS_LABEL[t.status]}</span></a>`).join('');

document.getElementById('content').innerHTML = `
  <section class="banner">
    <div class="wrap mod-banner">
      <div>
        <div class="crumbs"><a href="index.html">Home</a> / ${tab.label}</div>
        <div class="kicker">Step 0${tab.step} · ${d.kicker || ''}</div>
        <h1 class="display">${tab.label}</h1>
        <p class="mod-q">${d.question || tab.blurb}</p>
        <div class="sub"><span class="badge ${tab.status}">${STATUS_LABEL[tab.status]}</span><span>${tab.blurb}</span></div>
      </div>
      <svg class="mod-art" viewBox="0 0 320 240" aria-hidden="true">${(ART[tab.id] || pitchArt)()}</svg>
    </div>
  </section>
  <div class="wrap mod-page">
    <nav class="pstrip" aria-label="Decision pipeline">${strip}</nav>
    <section class="mod-grid">
      <div class="mod-card mod-plan"><h2>What it will do</h2>
        <div class="plan">${d.plan.map(([h, p], i) => `<div class="pl"><span>0${i + 1}</span><b>${h}</b><p>${p}</p></div>`).join('')}</div></div>
      <div class="mod-card mod-flow"><h2>How it connects</h2>
        <div class="flow"><h3>Inputs</h3><ul>${d.inputs.map(x => `<li>${x}</li>`).join('')}</ul>
          <div class="flow-me">${tab.label}</div>
          <h3>Feeds into</h3><ul>${(d.feeds || []).map(x => `<li>${x}</li>`).join('')}</ul></div></div>
    </section>
    <section class="mod-others"><div class="section-head"><h2>Other modules</h2></div><div class="om-grid">${others}</div></section>
  </div>`;
