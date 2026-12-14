/* Model of Play · club page. Data from scripts/build_site.py (docs/mop/data). Route: club.html#<league>/<season>/<club> */

let DATA=null,IDX=null,cur=null,BASE='';const LOADED={};
const $=id=>document.getElementById(id);
const logoOf=k=>DATA.teams[k].logo;
const relCls=r=>r>=.7?'r1':r>=.5?'r2':'r3', relTxt=r=>r>=.7?'reliable':r>=.5?'indicative':'noisy';
const col=(dir,p)=>dir===0?'var(--neu)':((dir>0?p:100-p)>=50?'var(--good)':'var(--bad)');
const fmt=(v,u)=>v+(u||'');
function form(f){return '<div class="form">'+f.map(r=>`<span class="f f${r}">${r}</span>`).join('')+'</div>'}
function club(){const t=DATA.teams[cur];$('club').innerHTML=`<div class="chero"><img src="${t.logo}"><h1>${t.name}</h1><div class="lg">${DATA.league_name} · ${DATA.season_label}</div></div>
<dl><div><dt>Data to</dt><dd title="${DATA.status}">${short(DATA.status)}</dd></div><div><dt>Rank</dt><dd>${t.rank} <span class="muted">of ${DATA.n_teams}</span></dd></div>
<div><dt>Record (W-D-L)</dt><dd>${t.rec}</dd></div><div><dt>Goal differential</dt><dd>${t.gd>0?'+':''}${t.gd}</dd></div>
<div><dt>Points</dt><dd>${t.pts}</dd></div><div><dt>Form</dt><dd>${form(t.form)}</dd></div>
${euroSide(t)}<div style="grid-column:1/3"><dt>Stadium</dt><dd>${t.coach.venue}</dd></div>
<div style="grid-column:1/3"><dt>Style in one line</dt><dd style="font-weight:500;font-size:13px">${oneLine(t)}</dd></div></dl>`}
const img=p=>(DATA.img[cur]||{})[p]||'';
// ---- European cups (calendar, results and league-phase standing only: metrics stay league-only)
const ordn=n=>n+(['th','st','nd','rd'][(n%100-20)%10]||['th','st','nd','rd'][n%100]||'th');
const crest=(src,name)=>src?`<img src="${src}" alt="">`:`<span class="ini" title="${name}">${initials(name)}</span>`;
const oppCell=(logo,name,href)=>`<div class="mt">${crest(logo,name)}${href?`<a href="${href}">${name}</a>`:name}</div>`;
const euStanding=c=>c.rank?`${ordn(c.rank)} of ${c.n} · ${c.pts} pts`:`out in the ${c.out}`;
function euroSide(t){const E=t.europe||[];if(!E.length)return '';
 return `<div style="grid-column:1/3"><dt>Europe</dt><dd style="font-size:13px">${E.map(c=>`<b>${c.abbr}</b> <span class="muted">${euStanding(c)}</span>`).join('<br>')}</dd></div>`}
function allMatches(t){const today=new Date().toISOString().slice(0,10);
 const L=t.matches.map(m=>({date:m.date,time:'',label:'GW'+m.week,ha:m.ha,opp:m.opp,logo:logoOf(m.opp_logo_key),score:m.score,res:m.res}));
 const U=t.upcoming.map(m=>({date:m.date,time:m.time,label:'GW'+m.week,ha:m.ha,opp:m.opp,logo:logoOf(m.opp_logo_key),score:'',res:''}));
 const E=(t.europe||[]).flatMap(c=>c.matches.map(m=>({...m,logo:m.opp_logo,href:m.opp_href,comp:c.abbr})));
 const all=[...L,...U,...E];
 return {prev:all.filter(m=>m.score).sort((a,b)=>b.date.localeCompare(a.date))[0],
         next:all.filter(m=>!m.score&&m.date>=today).sort((a,b)=>(a.date+a.time).localeCompare(b.date+b.time))[0]}}
const initials=p=>p.replace(/\./g,'').split(' ').map(w=>w[0]).join('').slice(0,2).toUpperCase();
const face=p=>img(p)?`<img src="${img(p)}">`:initials(p);
function coachCard(){const c=DATA.teams[cur].coach2,k=c.current,f=v=>v==null?'–':v;
 if(!k||!k.name){$('coach').innerHTML='<h2>Head coach</h2><div class="muted" style="margin-top:6px">No coach data for this club yet.</div>';return}
 $('coach').innerHTML=`<h2>Head coach</h2><div class="nm">${k.name}</div><div class="muted">${k.nat||''} · since ${k.start}</div>
 <dl class="kv"><div><dt>Matches (this season)</dt><dd>${k.n}</dd></div><div><dt>Record (W-D-L)</dt><dd>${k.rec||'–'}</dd></div>
 <div><dt>Points per game</dt><dd>${f(k.ppg)}</dd></div><div><dt>Most used formation</dt><dd>${k.formation} <span class="muted">${k.f_share}%</span></dd></div>
 <div><dt>Goals for / against pg</dt><dd>${f(k.gf)} / ${f(k.ga)}</dd></div><div><dt>xG difference pg</dt><dd>${k.xgd==null?'–':(k.xgd>0?'+':'')+k.xgd}</dd></div></dl>
 ${c.previous.map(p=>`<div class="prev">Before: <b>${p.name}</b> (until ${p.end}) · ${p.n} matches, ${p.rec}, ${f(p.ppg)} PPG · ${p.formation}</div>`).join('')}
 <div class="note" style="margin-top:8px">${DATA.league_name} this season · xG from event data (${k.n_ev} of ${k.n} matches)</div>`}
// player ratings (fmptool.rating): box coloured by band - a higher rating is clearly better
const RB=v=>v==null?'':`<span class="rb ${v<6?'rb1':v<6.5?'rb2':v<7?'rb3':v<8?'rb4':'rb5'}">${Number(v).toFixed(1)}</span>`;
const pslug=s=>s.normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[^\x00-\x7f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
function plink(t,name,inner){return t.ratings&&t.ratings.players[name]?`<a class="plink" href="player.html#${DATA.league}/${DATA.season}/${t.slug}/${pslug(name)}">${inner||name}</a>`:(inner||name)}
function xiRate(t,name){const R=t.ratings&&t.ratings.players[name];return R&&R.avg?`<span class="xir" title="average match rating this season (${R.apps} rated matches)">${RB(R.avg)}</span>`:''}
function rbClub(date,i){const t=DATA.teams[cur],R=t.ratings,M=R&&R.matches[date];if(!M||!window.rbOpen)return;const p=M.players[i],mt=t.matches.find(x=>x.date===date)||{};
 rbOpen({name:p[0],face:face(p[0]),role:p[1],minutes:p[2],rating:p[3],row:p[5],cols:R.breakdown_cols,typical:R.typical,date,opp:mt.opp,ha:mt.ha,score:mt.score,league:DATA.league_name})}
function rcell(t,name){const R=t.ratings&&t.ratings.players[name];if(!R||!R.ranked)return '<span class="muted">–</span>';
 const tip=`Season rating ${R.rating} · ${R.pct!=null?ordn(R.pct)+' percentile of '+R.pool+' '+DATA.league_name+' '+R.role+' regulars':'no percentile yet'} · reliability ${R.rel} · average match rating ${R.avg}`;
 return `<span title="${tip}">${RB(R.rating)}${R.pct!=null?`<span class="rpct">${ordn(R.pct)} · ${R.role}</span>`:''}</span>`}
function mdet(t,m){const M=t.ratings&&t.ratings.matches[m.date];if(!M)return '';
 return `<tr class="mdet" id="md-${m.date}" style="display:none"><td></td><td colspan="6"><div class="rgrid">`+M.players.map(([n,r,mi,v,st],i)=>
  `<div class="rp${st?'':' sub'}"><span class="rbclick" title="Rating breakdown" onclick="rbClub('${m.date}',${i})">${RB(v)}</span><b>${plink(t,n)}</b><span class="tag">${r}</span><span class="muted">${mi}'</span></div>`).join('')+
  `</div><div class="note">Match ratings 3–10 (6.8 ≈ average) · starters first · players with ≥ 10 minutes</div></td></tr>`}
function togM(d){const e=document.getElementById('md-'+d);if(e)e.style.display=e.style.display==='none'?'':'none'}
function roster(){const t=DATA.teams[cur],R=t.roster;
 const lines=`<svg viewBox="0 0 80 100" preserveAspectRatio="none" fill="none" stroke="#ffffffb0" stroke-width=".4">
  <rect x="1" y="1" width="78" height="98"/><line x1="1" y1="50" x2="79" y2="50"/><circle cx="40" cy="50" r="10"/>
  <rect x="20" y="1" width="40" height="15"/><rect x="30.5" y="1" width="19" height="5.5"/><path d="M32 16 A10 10 0 0 0 48 16"/>
  <rect x="20" y="84" width="40" height="15"/><rect x="30.5" y="93.5" width="19" height="5.5"/><path d="M32 84 A10 10 0 0 1 48 84"/></svg>`;
$('ro').innerHTML=`<div class="pitchwrap"><div class="mc-card"><h3>Most used XI · ${R.formation}</h3>
  <div class="pitch">${lines}${R.xi.map(p=>`<div class="pp" style="left:${p.x}%;top:${p.y}%">${plink(t,p.player,`<div class="ph">${face(p.player)}</div>`)}${xiRate(t,p.player)}<b>${plink(t,p.player)}</b><span class="tag">${p.role}</span> ${p.min}'</div>`).join('')}</div>
  <div class="note" style="margin-top:8px">Attacking upwards · ${R.rule.toLowerCase()} (formation roles of the ${R.formation})</div></div>
 <div><div class="mc-card"><h3>Formations</h3><div style="font-size:28px;font-weight:700">${R.formation} <span class="muted" style="font-size:14px">${R.share}% of ${R.n} starts</span></div>
  <div class="chips">${R.others.map(([f,n])=>`<span>${f} · ${n}</span>`).join('')}</div><div class="note" style="margin-top:6px">Starting formation per match (Opta set-up event)</div></div>
 <div class="mc-card" style="margin-top:14px"><h3>Squad · ${DATA.league_name} minutes</h3><table><tr><th></th><th>Player</th><th>Role</th><th>Apps</th><th>Starts</th><th>Min</th><th>Rating</th></tr>`+
 R.squad.map(p=>`<tr><td>${img(p.player)?`<img class="sm" src="${img(p.player)}">`:''}</td><td>${plink(t,p.player)}</td><td><span class="tag">${p.role}</span></td><td>${p.apps}</td><td>${p.starts}</td><td>${p.min}</td><td>${rcell(t,p.player)}</td></tr>`).join('')+
 `</table></div></div></div>`}
async function zoomTo(k,i,j){if(i!==undefined)await loadFine();const t=DATA.teams[cur],el=document.getElementById('map-'+k),old=el.querySelector('svg').getAttribute('viewBox').split(' ').map(Number);
 ZOOM[k]=i===undefined?null:[i,j];const def=SECTIONS.flatMap(s=>s[2]).flatMap(p=>Array.isArray(p[0])?p:[p]).find(p=>p[0]===k);
 el.outerHTML=panel(t,...def);const svg=document.getElementById('map-'+k).querySelector('svg');
 const to=svg.getAttribute('viewBox').split(' ').map(Number);svg.setAttribute('viewBox',old.join(' '));animVB(svg,old,to)}
function mapsHtml(t){const seg=`<div class="seg"><button class="${mapMode==='team'?'on':''}" onclick="mapMode='team';metrics()">Team</button><button class="${mapMode==='diff'?'on':''}" onclick="mapMode='diff';loadFine().then(metrics)">vs league average</button></div>`;
 const legend=mapMode==='team'?`<span><span class="sw" style="background:linear-gradient(90deg,${BLUE(.05)},${BLUE(1)})"></span>per match, scaled to the team's own maximum · zone labels = share of the team's events</span>`:
  `<span><span class="sw" style="background:rgba(33,102,172,.85)"></span>more than the league</span><span><span class="sw" style="background:rgba(191,129,45,.85)"></span>less</span><span>colour = events per match vs the league (volume) · labels = share of the team's own events vs the league share, in points (distribution) · style, not good or bad</span>`;
 return SECTIONS.map(([name,cols,ps],si)=>`<div class="mc-card" style="margin-top:14px"><div style="display:flex;justify-content:space-between;align-items:center"><h3 style="margin:0">${name}</h3>${si===0?seg:''}</div>
  <div class="maps" style="grid-template-columns:repeat(${cols},1fr);margin-top:12px">${ps.map(p=>Array.isArray(p[0])?`<div class="stack">${p.map(q=>panel(t,...q)).join('')}</div>`:panel(t,...p)).join('')}</div>
  ${si<2?`<div class="legend">${legend}<span>· 18 zones: 6 bands × 3 equal lanes, numbered 1–18 from the own goal · ranks: 1 = most / highest</span></div>`:
   `<div class="legend"><span>${Object.entries(SPCOL).map(([k,c])=>`<span class="sw" style="background:${c}"></span>${k}`).join(' &nbsp; ')}</span><span>· attacking half, attacking upwards · penalties excluded</span></div>`}</div>`).join('')+
 `<div class="note" style="margin-top:6px">Event data to GW${DATA.week} · attacking upwards · own frame (defence maps: own goal at the bottom)</div>`}
function reportCard(t){if(!t.report)return `<p class="muted">${DATA.home?`The full model-of-play report is built when ${t.name} are ${IDX.home.name}'s next opponent, then kept until the match.`:`Full model-of-play reports are written for ${IDX.home.name} and their ${IDX.leagues[0].name} opponents. This page covers every club.`}</p>`;
 return `<div class="rep"><div><span class="tag">${t.report.kind==='live'?'LIVE':'NEXT OPPONENT'}</span><div class="muted" style="margin-top:6px">${t.report.note}</div></div>
 <a class="mc-btn" href="${t.report.href}">Open report →</a></div>`}
function chapterLink(t,phase){if(!phase)return '';return t.report?`<a class="link" href="${t.report.href}#${phase}">Full chapter →</a>`:''}
function pbar(lbl,p,dir){return `<div class="pbar"><span>${lbl}</span><div class="mc-bar"><i style="width:${p}%;background:${col(dir,p)}"></i><b style="left:50%"></b></div><span>${Math.round(p)}</span></div>`}
function overview(){const t=DATA.teams[cur],s=t.season,sp=t.season_pct;const {prev:last,next:nx}=allMatches(t);
 const around=DATA.table.filter(r=>Math.abs(r.rank-t.rank)<=2||r.rank<=1);
 $('ov').innerHTML=`<div class="grid">
 <div class="mc-card"><h3>Model of play</h3>${t.cards.map(c=>pbar(c.dim,c.pct,['Chance creation','Box access','Ball winning','Denial'].includes(c.dim)?1:0)).join('')}
  <div class="note">League percentile per dimension · tick = league middle</div><a class="link" onclick="tab('me')" href="#">View metrics →</a></div>
 <div class="mc-card"><h3>Matches</h3>${last?`<div class="note">Previous match · ${last.label} · ${last.date}</div>
  <div class="mt" style="margin:10px 0 14px"><img src="${t.logo}">${t.name}<span class="score">${last.score}</span>${crest(last.logo,last.opp)}${last.opp}</div>`:''}
  ${nx?`<div class="note">Next match · ${nx.label} · ${nx.date} ${nx.time}</div>
  <div class="mt" style="margin:10px 0 14px"><img src="${t.logo}">${t.name}<span class="score" style="color:var(--muted)">${nx.ha==='H'?'vs':'@'}</span>${crest(nx.logo,nx.opp)}${nx.opp}</div>`:''}
  <a class="link" onclick="tab('mt')" href="#">View more →</a></div>
 <div class="mc-card"><h3>Season metrics</h3>
  ${[['Goals per game','gf',1],['Goals conceded per game','ga',-1],['xG per game','xg',1],['xGA per game','xga',-1]].map(([l,k,d])=>
   `<div class="mrow"><div class="mhead"><span>${l}</span><span class="pill" style="color:${col(1,sp[k])};border-color:${col(1,sp[k])}">${s[k]}</span></div><div class="mc-bar"><i style="width:${sp[k]}%;background:${col(1,sp[k])}"></i></div></div>`).join('')}
  <div class="note">xG = own model, all shots incl. set pieces</div></div>
 <div class="mc-card"><h3>Most similar styles</h3>${t.similar.map(([n,v])=>pbar(n,v,0)).join('')}<div class="note">Closest clubs on the style dimensions (chance creation, ball winning and denial left out)</div></div>
 ${contribCard(t)}
 <div class="mc-card usedp" style="grid-column:1/-1"><h3>Most used players</h3><div class="players">${t.players.map(p=>`<div class="pl"><div class="ph">${face(p.name)}</div><b>${p.name}</b><span class="tag">${p.role}</span> ${p.min}'</div>`).join('')}</div>
  <div class="note" style="margin-top:8px">Top 11 by league minutes · main role from Opta formation slots</div></div>
 <div class="mc-card" style="grid-column:1/-1"><h3>League table</h3>${tableHtml(around)}<a class="link" onclick="tab('tb')" href="#">View more →</a></div></div>`}
function contribCard(t){const C=t.ratings&&t.ratings.contrib;if(!C||!C.length)return '';
 const top=C.slice(0,5),mx=Math.max(...top.map(c=>c[1]+c[2]))||1;
 return `<div class="mc-card gacard"><h3>Goal contributions</h3>${top.map(([n,g,a,pen])=>`<div class="ga">
  <div class="gaface">${face(n)}</div><div class="gamain"><div class="gahead"><span class="ganame">${plink(t,n)}</span><span class="gatot">${g+a}</span></div>
  <div class="gabar"><i class="g" style="width:${g/mx*100}%"></i><i class="a" style="width:${a/mx*100}%"></i></div>
  <div class="gasub">${g} goal${g===1?'':'s'}${pen?` (${pen} pen)`:''} · ${a} assist${a===1?'':'s'}</div></div></div>`).join('')}
  <div class="note"><span class="gakey g"></span> goals <span class="gakey a"></span> assists · ${DATA.league_name} only, Opta's goal and assist tags (own goals excluded)</div></div>`}
function tableHtml(rows){return `<table><tr><th>#</th><th>Club</th><th>MP</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>GD</th><th>Pts</th><th>Form</th></tr>`+
 rows.map(r=>`<tr class="${r.key===cur?'me':''}"><td>${r.rank}</td><td><div class="mt"><img src="${logoOf(r.key)}">${r.name}</div></td><td>${r.mp}</td><td>${r.w}</td><td>${r.d}</td><td>${r.l}</td><td>${r.gf}</td><td>${r.ga}</td><td>${r.gd>0?'+':''}${r.gd}</td><td><b>${r.pts}</b></td><td>${form(r.form)}</td></tr>`).join('')+'</table>'}
function matches(){const t=DATA.teams[cur];$('mt').innerHTML=`<div class="mc-card"><h3>Matches · ${DATA.league_name} ${DATA.season_label}</h3><table><tr><th>GW</th><th>Date</th><th></th><th>Opponent</th><th>Score</th><th></th><th>Team rating</th></tr>`+
 t.upcoming.slice().reverse().map(m=>`<tr class="up"><td>${m.week}</td><td>${m.date} ${m.time}</td><td>${m.ha}</td><td><div class="mt"><img src="${logoOf(m.opp_logo_key)}">${m.opp}</div></td><td>upcoming</td><td></td><td></td></tr>`).join('')+
 t.matches.map(m=>{const M=t.ratings&&t.ratings.matches[m.date];return `<tr${M?` class="clk" onclick="togM('${m.date}')"`:''}><td>${m.week}</td><td>${m.date}</td><td>${m.ha}</td><td><div class="mt"><img src="${logoOf(m.opp_logo_key)}">${m.opp}</div></td><td class="score" style="text-align:left">${m.score}</td><td><span class="f f${m.res}">${m.res}</span></td><td>${M?RB(M.team)+' <span class="muted">▾</span>':''}</td></tr>`+mdet(t,m)}).join('')+
 `</table><div class="note">Results from the season calendar · next 5 fixtures shown · kick-off in local time${t.ratings?' · click a match for the player ratings (team rating = minutes-weighted average)':''}</div></div>`+
 (t.europe||[]).map(c=>`<div class="mc-card" style="margin-top:14px"><h3>${c.name} ${DATA.season_label} <span class="muted" style="font-weight:500">· ${c.rank?'league phase '+euStanding(c):euStanding(c)}</span></h3>
  <table><tr><th>Round</th><th>Date</th><th></th><th>Opponent</th><th>Score</th><th></th></tr>`+
  c.matches.slice().reverse().map(m=>`<tr class="${m.score?'':'up'}"><td>${m.label.replace(c.abbr+' ','')}</td><td>${m.date} ${m.score?'':m.time}</td><td>${m.ha}</td><td>${oppCell(m.opp_logo,m.opp,m.opp_href)}</td>
   ${m.score?`<td class="score" style="text-align:left">${m.score}</td>`:'<td>upcoming</td>'}<td>${m.res?`<span class="f f${m.res}">${m.res}</span>`:''}</td></tr>`).join('')+
  `</table><div class="note">Calendar and results only: metrics and ranks on this site stay league-only · kick-off in CET</div></div>`).join('')}
function metrics(){const t=DATA.teams[cur];
 $('me').innerHTML=`<div class="styleline" style="margin-top:0"><span>Style in one line</span>${oneLine(t)}<div class="sprof">${styleProfile(t)}</div><div class="snote">Every dimension, league percentile in 5 bands: very low &lt;20 · low · middle 40–60 · high · very high ≥80 · † provisional</div></div>`+(t.coach.changes.length?`<div class="warn" style="margin:0 0 14px">Coach change: ${t.coach.changes.map(c=>c.name+' until '+c.end).join(', ')}, then ${t.coach.name}. These numbers cover the whole season; a split by coach comes later.</div>`:'')+`<div class="mc-card stripcard"><h3>Where ${t.name} sits in the ${DATA.league_name}</h3><div id="heat"></div></div>
 `+['Attack','Defence'].map(g=>`<div class="mc-sec">Dimensions · ${g}</div><div class="grid">`+t.cards.filter(c=>c.group===g).map(c=>`<div class="mc-card"><div class="dimhead"><h4>${c.dim}${c.provisional?' <span class="prov">provisional</span>':''}</h4><span class="dimpct">${Math.round(c.pct)}<span class="note"> pct</span></span></div>`+
 c.metrics.map(m=>`<div class="mrow"><div class="mhead"><span>${m.label}</span><span class="pill" style="color:${col(m.dir,m.pct)};border-color:${col(m.dir,m.pct)}">${fmt(m.value,m.unit)}</span></div>
  <div class="mc-bar"><i style="width:${m.pct}%;background:${col(m.dir,m.pct)}"></i><b style="left:50%"></b></div>
  <div class="sub"><span>Rank ${m.rank}/${DATA.n_teams} · league ${fmt(m.avg,m.unit)}</span><span class="rel ${relCls(m.rel)}" title="split-half reliability">${relTxt(m.rel)} ${m.rel.toFixed(2)}</span></div></div>`).join('')+
 `${chapterLink(t,c.metrics[0].phase)}</div>`).join('')+`</div>`).join('')+`
 <div class="note" style="margin-top:12px">Bars = league percentile. Green / red only where a direction is clearly better; style metrics in blue. Reliability: odd vs even game weeks, corrected to a full season. Provisional (†) = too noisy in this league to read yet (split-half reliability below 0.5).</div>
 `+mapsHtml(t);
 stripSVG();}

// ---- league fingerprint + style map as plain SVG (no plotly on the club pages)
const HC=[[241,245,251],[127,167,220],[18,63,140]];
const heatCol=v=>{const p=v/100,[a,b,f]=p<.5?[HC[0],HC[1],p/.5]:[HC[1],HC[2],(p-.5)/.5];return `rgb(${a.map((x,i)=>Math.round(x+(b[i]-x)*f)).join(',')})`};
// ---- strip plot: one line per dimension, every club placed by its percentile; the selected club in full colour,
// all others faded grey
function stripSVG(){const H=DATA.heat,T=DATA.teams[cur],L=124,R=132,W=660,x0=L,x1=W-R,top=24,rh=40;
 const X=v=>x0+v/100*(x1-x0), col=k=>H.dims.indexOf(k);
 const rows=STYLE.map(([d,pre,w])=>[d,pre,w]).filter(([d])=>col(d)>=0);
 const DEF=['Ball winning','Press','Denial'],groups=[['Attack',rows.filter(([d])=>!DEF.includes(d))],['Defence',rows.filter(([d])=>DEF.includes(d))]];
 let o='',y=top;
 o+=`<g font-size="10" fill="#8a94a6" text-anchor="middle">${[0,20,40,60,80,100].map(v=>`<text x="${X(v)}" y="12">${v}</text>`).join('')}</g>`;
 groups.forEach(([g,rs])=>{o+=`<text x="0" y="${y+12}" font-size="11" font-weight="700" fill="#64748b" letter-spacing=".06em">${g.toUpperCase()}</text>`;y+=18;
  rs.forEach(([d,pre,w])=>{const j=col(d),cy=y+rh/2,me=H.z[H.teams.indexOf(cur)][j],card=T.cards.find(c=>c.dim===d);
   o+=`<text x="0" y="${cy+4}" font-size="12.5" fill="#0f172a">${pre}${card&&card.provisional?'†':''}</text>
    <rect x="${X(40)}" y="${cy-12}" width="${X(60)-X(40)}" height="24" fill="#eef2f7"/>
    <line x1="${x0}" x2="${x1}" y1="${cy}" y2="${cy}" stroke="#cbd5e1" stroke-width="1.5"/>
    ${[20,40,60,80].map(v=>`<line x1="${X(v)}" x2="${X(v)}" y1="${cy-5}" y2="${cy+5}" stroke="#cbd5e1"/>`).join('')}`;
   H.teams.filter(k=>k!==cur).forEach(k=>{const v=H.z[H.teams.indexOf(k)][j];
    o+=`<g class="clk fade" onclick="switchClub('${k}')"><title>${DATA.teams[k].name} · ${d}: ${Math.round(v)}</title>
     <image href="${DATA.teams[k].logo}" x="${X(v)-7.5}" y="${cy-7.5}" width="15" height="15"/></g>`});
   o+=`<image href="${T.logo}" x="${X(me)-14}" y="${cy-14}" width="28" height="28" pointer-events="none"/>
    <text x="${x1+26}" y="${cy-1}" font-size="15" font-weight="800" style="fill:var(--club)">${Math.round(me)}</text>
    <text x="${x1+26}" y="${cy+13}" font-size="10.5" fill="#64748b">${w[band(me)]}</text>`;
   y+=rh});y+=6});
 $('heat').innerHTML=`<svg viewBox="0 0 ${W} ${y}" style="width:100%;display:block">${o}</svg>
  <div class="note">League percentile per dimension (grey band = middle 40–60) · click a logo to open that club · † provisional</div>`}
// ---- data loading: index once, the league file once, one small file per club when it is opened, fine grids on zoom
const short=st=>String(st).split(' (')[0];
const keyOf=slug=>Object.keys(DATA.teams).find(k=>DATA.teams[k].slug===slug);
async function getJSON(u){const r=await fetch(u);if(!r.ok)throw new Error(u+' '+r.status);return r.json()}
async function loadClub(k){if(LOADED[k])return;const d=await getJSON(BASE+'clubs/'+DATA.teams[k].slug+'.json');
 try{d.ratings=await getJSON(BASE+'clubs/'+DATA.teams[k].slug+'.ratings.json')}catch(e){d.ratings=null}
 DATA.img[k]=d.img;delete d.img;Object.assign(DATA.teams[k],d);LOADED[k]=1}
async function loadFine(){if(!DATA.league_fine){const L=await getJSON(BASE+'league.fine.json');DATA.league_fine=Object.fromEntries(Object.entries(L).map(([k,f])=>[k,deq(f)]))}
 if(!FINEDATA[cur])FINEDATA[cur]=await getJSON(BASE+'clubs/'+DATA.teams[cur].slug+'.fine.json')}
async function switchClub(k){await loadClub(k);cur=k;$('sel').value=k;for(const z in ZOOM)ZOOM[z]=null;render();
 const h='#'+[DATA.league,DATA.season,DATA.teams[k].slug].join('/');if(location.hash!==h)history.pushState(null,'',h)}
function clubColour(){const c=DATA.teams[cur].col||'#1e293b';document.body.style.setProperty('--club',c)}
function route(){const [lg,se,sl]=location.hash.slice(1).split('/');const L=IDX.leagues.find(x=>x.key===lg)||IDX.leagues.find(x=>x.key===IDX.home.league);
 return {L,season:L.season,slug:(L.clubs.find(c=>c.slug===sl)||{}).slug||(L.key===IDX.home.league?IDX.home.slug:L.clubs[0].slug)}}
async function boot(){IDX=IDX||await getJSON('data/index.json');const {L,season,slug}=route();
 if(!DATA||DATA.league!==L.key){BASE=`data/${L.key}/${season}/`;DATA=await getJSON(BASE+'league.json');DATA.img={};for(const k in LOADED)delete LOADED[k];for(const k in FINEDATA)delete FINEDATA[k];for(const k in FINE)delete FINE[k];
  const ls=$('lsel');ls.innerHTML='';IDX.leagues.forEach(x=>ls.add(new Option(x.name,x.key)));ls.value=L.key;
  ls.onchange=()=>{const x=IDX.leagues.find(y=>y.key===ls.value);location.hash='#'+[x.key,x.season,x.key===IDX.home.league?IDX.home.slug:x.clubs[0].slug].join('/')};
  const sel=$('sel');sel.innerHTML='';DATA.order.forEach(k=>sel.add(new Option(DATA.teams[k].name,k)));sel.onchange=()=>switchClub(sel.value)}
 await switchClub(keyOf(slug))}
window.addEventListener('popstate',boot);window.addEventListener('hashchange',boot);
function banner(){const t=DATA.teams[cur];document.title=`${t.name} · Team Analysis · ${SITE.title}`;
 $('crumb-league').textContent=DATA.league_name;$('club-name').textContent=t.name;$('club-logo').src=t.logo;
 $('club-sub').innerHTML=`<span>${DATA.league_name} ${DATA.season_label}</span><span title="${DATA.status}">Data to ${short(DATA.status)}${DATA.results_to?' · results to '+DATA.results_to:''}</span><span>Rank ${t.rank} of ${DATA.n_teams}</span>`;
 mopMenu(cur===DATA.home?'home':'explore','../',IDX)}
function table(){const t=DATA.teams[cur],me=new Set((t.europe||[]).map(c=>c.comp));
 $('tb').innerHTML=`<div class="mc-card"><h3>${DATA.league_name} table · ${DATA.status}</h3>${tableHtml(DATA.table)}</div>`+
 (IDX.europe||[]).filter(c=>me.has(c.key)).map(c=>`<div class="mc-card" style="margin-top:14px"><h3>${c.name} · league phase</h3>${euroTable(c,(t.europe.find(x=>x.comp===c.key)||{}))}</div>`).join('')}
function euroTable(c,mine){const myId=mine&&mine.rank?c.table[mine.rank-1].id:null;
 return `<table class="eu"><tr><th>#</th><th>Club</th><th>MP</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>GD</th><th>Pts</th><th>Form</th></tr>`+
 c.table.map(r=>`<tr class="z-${r.zone}${r.id===myId?' me':''}"><td>${r.rank}</td><td>${oppCell(r.logo,r.name,r.href)}</td><td>${r.mp}</td><td>${r.w}</td><td>${r.d}</td><td>${r.l}</td><td>${r.gf}</td><td>${r.ga}</td><td>${r.gd>0?'+':''}${r.gd}</td><td><b>${r.pts}</b></td><td>${form(r.form)}</td></tr>`).join('')+
 `</table><div class="legend eu-legend">${c.zones.map(([,z,lbl])=>`<span><span class="sw z-${z}"></span>${lbl}</span>`).join('')}<span>· order: points, goal difference, goals, away goals, wins, away wins${c.phase_done?'':' · league phase in progress'}</span></div>`}
let curTab='ov';
function tab(id){curTab=id;document.querySelectorAll('.mc-tabs a[data-t]').forEach(a=>a.classList.toggle('on',a.dataset.t===id));
 ['ov','ro','mt','me','tb'].forEach(k=>$(k).hidden=k!==id);if(id==='me')metrics();}
function repCard(){$('rep').innerHTML=`<h2>Full report</h2>${reportCard(DATA.teams[cur])}`}
function render(){clubColour();banner();club();coachCard();repCard();roster();overview();matches();table();if(curTab==='me')metrics();}
document.querySelectorAll('.mc-tabs a[data-t]').forEach(a=>a.onclick=e=>{e.preventDefault();tab(a.dataset.t)});
boot().catch(e=>{$('ov').innerHTML=`<div class="warn">Could not load the club data (${e.message}). Open the site over http (GitHub Pages or python3 -m http.server).</div>`});
