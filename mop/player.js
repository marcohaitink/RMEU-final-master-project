/* Squadra · player page. Data from scripts/build_site.py (docs/mop/data/<league>/<season>/clubs/<club>.{json,
   ratings.json,players.json (index), players/<player>.json}). Route: player.html#<league>/<season>/<club>/<player>. Ratings and stats are league-only;
   European matches are listed with minutes only. Pitch helpers (PG, SX, SY, BLUE) come from maps.js. */
const $=id=>document.getElementById(id);
let L=null,C=null,RT=null,P=null,PR=null,BASE='';
const RB=(v,big)=>v==null?'<span class="muted">–</span>':`<span class="rb ${big?'rbig ':''}${v<6?'rb1':v<6.5?'rb2':v<7?'rb3':v<8?'rb4':'rb5'}">${Number(v).toFixed(big?2:1)}</span>`;
const RCOL=v=>v<6?'#d9534f':v<6.5?'#e8853a':v<7?'#d39b1c':v<8?'#2f9e6a':'#2a5ca8';
const ordn=n=>n+(n%100>10&&n%100<14?'th':['th','st','nd','rd'][n%10]||'th');
const slug=s=>s.normalize('NFKD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const age=d=>{if(!d)return null;const b=new Date(d),n=new Date();let a=n.getFullYear()-b.getFullYear();if(n<new Date(n.getFullYear(),b.getMonth(),b.getDate()))a--;return a};
const pctCol=p=>p==null?'#c9ccd2':p>=80?'#2f9e6a':p>=60?'#7cb98f':p>=40?'#b9bcc4':p>=20?'#e3a08c':'#d9534f';
const fmtN=(v,k)=>v==null?'–':k==='pct'?v.toFixed(0)+'%':Math.abs(v)>=10?v.toFixed(0):Math.abs(v)>=1?v.toFixed(1):v.toFixed(2);
async function getJSON(u){const r=await fetch(u);if(!r.ok)throw new Error(u+' '+r.status);return r.json()}

function route(){const [lg,se,cl,pl]=location.hash.slice(1).split('/');return {lg,se,cl,pl}}
async function boot(){const {lg,se,cl,pl}=route();BASE=`data/${lg}/${se}/`;
 L=await getJSON(BASE+'league.json');const key=Object.keys(L.teams).find(k=>L.teams[k].slug===cl);
 C=Object.assign({key},L.teams[key],await getJSON(BASE+`clubs/${cl}.json`));
 RT=await getJSON(BASE+`clubs/${cl}.ratings.json`).catch(()=>null);PR=await getJSON(BASE+`clubs/${cl}.players.json`);
 const name=Object.keys(PR).find(n=>PR[n].slug===pl);if(!name){$('pl-name').textContent='Player not found';return}
 P=PR[name].stats?PR[name]:await getJSON(BASE+`clubs/${cl}.players/${pl}.json`);   // index entry -> full profile
 P.r=RT&&RT.players[name];render()}

function header(){const b=P.bio||{},a=age(b.birth_date);document.title=`${P.name} · ${C.name} · Squadra`;
 if(C.col)document.documentElement.style.setProperty('--club',C.col);
 $('crumb-club').textContent=C.name;$('crumb-club').href=`club.html#${route().lg}/${route().se}/${C.slug}`;
 const im=(C.img||{})[P.name];$('pl-face').innerHTML=im?`<img src="${im}" alt="">`:`<span>${P.name.split(' ').pop()[0]}</span>`;
 $('pl-name').textContent=P.name;
 $('pl-sub').innerHTML=`<img class="pl-logo" src="${C.logo}" alt=""> ${C.name} · ${L.league_name} ${L.season_label} · <span class="tag">${P.role}</span>`+
  (b.shirt?` · #${Math.round(b.shirt)}`:'')+(a?` · ${a} years`:'');
 const R=P.r;$('pcard').innerHTML=`<div class="pc-rate"><div class="note">Season rating</div>${R&&R.ranked?RB(R.rating,1):'<span class="muted">–</span>'}
  ${R&&R.pct!=null&&R.ranked?`<div class="pc-pct">${ordn(R.pct)} percentile · ${L.league_name} ${R.role} regulars (${R.pool})</div>`:'<div class="note">Rated from 270 minutes</div>'}</div>
  <dl><div><dt>Average match rating</dt><dd>${R&&R.avg?R.avg.toFixed(2):'–'}</dd></div><div><dt>Last 5 average</dt><dd>${R&&R.roll5?R.roll5.toFixed(2):'–'}</dd></div>
  <div><dt>Reliability</dt><dd title="share of the season value that is signal, not noise (grows with minutes)">${R?Math.round(100*R.rel)+'%':'–'}</dd></div>
  <div><dt>Minutes</dt><dd>${P.usage.min} <span class="muted">${P.usage.share}% of team</span></dd></div>
  <div><dt>Apps / starts</dt><dd>${P.usage.apps} / ${P.usage.starts}</dd></div></dl>`;
 const pos=P.positions.slice(0,4).map(([r,m])=>`<span>${r} · ${m}'</span>`).join('');
 $('pbio').innerHTML=`<h2>Profile</h2><div class="kv">`+[['Age',a?`<span title="born ${b.birth_date}">${a}</span>`:null],['Born',b.birth_date],['Nationality',b.nationality],['Height',b.height?Math.round(b.height)+' cm':null],
  ['Foot',b.foot],['Shirt',b.shirt?'#'+Math.round(b.shirt):null],['Position (Opta)',b.position]].map(([k,v])=>`<div><dt>${k}</dt><dd>${v??'–'}</dd></div>`).join('')+
  `</div><div class="prev"><b>Positions played</b> (formation roles, minutes)<div class="chips">${pos||'–'}</div></div>`}

function rbCell(date,v){return RT&&RT.matches[date]&&v!=null?`<span class="rbclick" title="Rating breakdown" onclick="rbPlayer('${date}')">${RB(v)}</span>`:RB(v)}
function rbPlayer(date){const M=RT&&RT.matches[date];if(!M||!window.rbOpen)return;const p=M.players.find(x=>x[0]===P.name);if(!p)return;const mt=C.matches.find(x=>x.date===date)||{};
 rbOpen({name:P.name,face:$('pl-face').innerHTML,role:p[1],minutes:p[2],rating:p[3],row:p[5],cols:RT.breakdown_cols,typical:RT.typical,date,opp:mt.opp,ha:mt.ha,score:mt.score,league:L.league_name})}
function trend(){const M=P.league_matches.filter(m=>m[4]!=null);if(!M.length)return '<div class="note">No rated matches yet.</div>';
 const W=640,H=170,pad=26,bw=Math.min(26,(W-pad*2)/M.length-4),y=v=>H-18-(v-3)/7*(H-32);
 const roll=M.map((m,i)=>{const s=M.slice(Math.max(0,i-4),i+1);return s.reduce((a,x)=>a+x[4],0)/s.length});
 const xs=M.map((m,i)=>pad+(i+.5)*(W-pad*2)/M.length);
 let g=`<svg viewBox="0 0 ${W} ${H}" class="trend">`+[6,7,8].map(v=>`<line x1="${pad}" x2="${W-pad}" y1="${y(v)}" y2="${y(v)}" stroke="#e7e3d6"/><text x="4" y="${y(v)+4}" class="ax">${v}</text>`).join('');
 g+=M.map((m,i)=>`<g><title>${m[0]} · ${m[2]}' · rating ${m[4]}</title><rect x="${xs[i]-bw/2}" y="${y(m[4])}" width="${bw}" height="${H-18-y(m[4])}" rx="3" fill="${RCOL(m[4])}" opacity="${m[3]?1:.55}"/>
  <text x="${xs[i]}" y="${y(m[4])-4}" class="bv">${m[4].toFixed(1)}</text><text x="${xs[i]}" y="${H-4}" class="ax" text-anchor="middle">${m[0].slice(5)}</text></g>`).join('');
 g+=`<polyline points="${roll.map((v,i)=>xs[i]+','+y(v)).join(' ')}" fill="none" stroke="#182231" stroke-width="2"/>`;
 return g+`</svg><div class="note">League matches · bar = match rating (faded = came off the bench) · line = 5-match rolling average</div>`}

function last5(){const M=P.league_matches.filter(m=>m[4]!=null).slice(-5).reverse();const byD=Object.fromEntries(C.matches.map(m=>[m.date,m]));
 return '<table>'+M.map(m=>{const c=byD[m[0]]||{};return `<tr><td class="muted">${m[0]}</td><td>${c.ha||''}</td><td>${c.opp||''}</td><td class="score">${c.score||''}</td><td class="muted">${m[2]}'</td><td>${rbCell(m[0],m[4])}</td></tr>`}).join('')+'</table>'}

function cats(){if(!P.cats||!P.cats.length)return '';
 return P.cats.map(([lab,v,p])=>`<div class="pbar"><span>${lab}</span><div class="mc-bar"><i style="width:${p??0}%;background:${pctCol(p)}"></i></div><span class="pv">${p==null?'–':ordn(p)}</span></div>`).join('')+
  `<div class="note">Value per 90 in each rating category, percentile among ${L.league_name} ${P.role} regulars</div>`}

const RSHORT={'Ball-Playing CB':'Ball-playing','Advanced CB':'Advanced','Overlapping CB':'Overlapping','Inside FB':'Inside FB',
 'Advanced WB':'Advanced WB','Wing-Back':'Wing-back','Holding FB':'Holding FB','Deep-Lying Playmaker':'Deep-lying playmaker',
 'Half-Back':'Half-back','Defensive Midfielder':'Defensive mid','Midfield Playmaker':'Playmaker','Attacking Midfielder':'Attacking mid','Outlet AM':'Outlet AM',
 'Box-to-Box Midfielder':'Box-to-box','Channel Midfielder':'Channel mid','Inside Forward':'Inside forward','Wide Outlet':'Wide outlet',
 'Wide Midfielder':'Wide mid','Wide Playmaker':'Wide playmaker','Poacher':'Poacher','Channel Forward':'Channel','Deep-Lying Forward':'Deep-lying',
 'Target Forward':'Target','Winger':'Winger'};
// role-mix radar: one axis per specialist role (recipe percentile among the group's regulars); dashed = last season
function roleRadar(R){const A=R.radar||[];const n=A.length;
 if(n<3)return A.map(([r,v])=>`<div class="pbar${r===R.role?' main':''}"><span>${r}</span><div class="mc-bar"><i style="width:${v??0}%;background:var(--ink)"></i></div><span class="pv">${v==null?'–':ordn(v)}</span></div>`).join('');
 const cx=190,cy=150,RR=100,ang=k=>-Math.PI/2+2*Math.PI*k/n,pt=(k,v)=>[cx+Math.cos(ang(k))*RR*v/100,cy+Math.sin(ang(k))*RR*v/100];
 const poly=vals=>vals.map((v,k)=>pt(k,v??0).map(c=>c.toFixed(1)).join(',')).join(' ');
 const rings=[25,50,75,100].map(q=>`<polygon points="${poly(A.map(()=>q))}" class="rr${q===100?' out':''}"/>`).join('');
 const axes=A.map(([r,v],k)=>{const[x,y]=pt(k,100);return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" class="ra${v==null?' na':''}"/>`}).join('');
 const prev=R.radar_prev&&R.radar_prev.axes&&R.radar_prev.axes.length===n?`<polygon points="${poly(R.radar_prev.axes.map(a=>a[1]))}" class="rp"/>`:'';
 const labs=A.map(([r,v],k)=>{const c=Math.cos(ang(k)),sn=Math.sin(ang(k));const[x,y]=pt(k,100);const lx=x+c*12,ly=y+sn*12+(sn>0.3?12:sn<-0.3?-4:4);
  const anc=c>0.3?'start':c<-0.3?'end':'middle';return `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${anc}" class="rl${r===R.role?' on':''}${v==null?' na':''}"><title>${r}${v==null?': not available for his position':''}</title>${RSHORT[r]||r} <tspan class="rv">${v==null?'n/a':v}</tspan></text>`}).join('');
 const dots=A.map(([r,v],k)=>v==null?'':`<circle cx="${pt(k,v)[0].toFixed(1)}" cy="${pt(k,v)[1].toFixed(1)}" r="3" class="rd"/>`).join('');
 const ticks=A.map(([r,v,t],k)=>{if(t==null||v==null)return '';const[x,y]=pt(k,t),a=ang(k),dx=-Math.sin(a)*6,dy=Math.cos(a)*6;
  return `<line x1="${(x-dx).toFixed(1)}" y1="${(y-dy).toFixed(1)}" x2="${(x+dx).toFixed(1)}" y2="${(y+dy).toFixed(1)}" class="rt"><title>${r} becomes possible from here (recipe score 0.5 = ${Math.round(t)}th percentile)</title></line>`}).join('');
 return `<svg viewBox="0 0 380 300" class="radar" role="img" aria-label="Role mix: ${A.map(([r,v])=>r+' '+(v??'n/a')).join(', ')}">${rings}${axes}${prev}<polygon points="${poly(A.map(a=>a[1]))}" class="rs"/>${ticks}${dots}${labs}</svg>
  <div class="rleg"><span><i class="ls"></i>This season</span>${prev?`<span><i class="lp"></i>Last season (${R.radar_prev.minutes} min)</span>`:''}<span><i class="lt"></i>Role becomes possible</span><span class="muted">Rings: 25th, 50th, 75th, 100th</span></div>`}

function roleCard(){const R=P.role_profile;if(!R)return '';const G=R.group_label||R.group;
 const close=R.near_label||(R.margin<0.25?'close':R.margin<0.6?'some way off':'clear');
 const chip=(t,c)=>t?`<span class="rchip ${c||''}">${t}</span>`:'';
 const oopTxt=R.oop?` Out of possession: ${R.oop.toLowerCase()} (${R.oop_desc}).`:'';
 return `<div class="mc-card role" style="margin-top:14px"><h3>Role profile</h3>
  <div class="rhead">${chip(R.role,'main')}${chip(R.tag)}${R.oop?chip('Out of possession: '+R.oop,'oop'):''}</div>
  <p class="rdesc">${R.fallback?`<b>${R.role}</b>: no role stands out. None of his role recipes reaches its threshold, so he gets the standard role.${oopTxt} Closest to becoming possible: <b>${R.near}</b> <span class="muted">(${close})</span>.`:
   `<b>${R.role}</b>: ${R.desc}${R.tag?`, ${R.tag_desc}`:''}.${oopTxt}${R.near?` Nearest other role: <b>${R.near}</b> <span class="muted">(${close})</span>.`:''}`}${R.blend_prev_min?` <span class="muted">The role also draws on ${R.blend_prev_min} minutes from last season until he reaches 900 minutes this season.</span>`:''}</p>
  <div class="${R.group==='GK'?'':'grid2 '}rgrid2">${R.group==='GK'?'':`<div><h4>Role mix</h4>${roleRadar(R)}<div class="note">How closely his play matches each role's recipe: percentile among ${L.league_name} regular ${G} (${R.pool}). A role becomes possible past its tick (recipe score 0.5); his role is the one furthest out among those, otherwise the standard role. n/a: not open to his position.</div></div>`}
  <div><h4>${R.role}${R.tag?' ('+R.tag.toLowerCase()+')':''} KPIs</h4><table class="rk">${R.kpis.map(([k,lab,low,v,p])=>`<tr><td>${lab}${low?' <span class="muted">↓</span>':''}</td><td>${fmtN(v)}</td><td style="width:42%"><div class="pbar" style="margin:0"><div class="mc-bar"><i style="width:${p??0}%;background:${pctCol(p)}"></i></div><span class="pv">${p==null?'–':ordn(p)}</span></div></td></tr>`).join('')}</table></div></div>
  <div class="note">${R.group==='GK'?"Keeper role from Opta events: involvement in build-up (open-play passes, short goal kicks vs long balls), compared within goalkeepers":"Roles after Football Manager 26's role definitions, inferred from Opta events: activity relative to the team and where on the pitch it happens, compared within "+G}</div>${R.calc?`<a href="#" class="rcalc-link" onclick="roleCalcOpen();return false">How was this role worked out? See the full calculation →</a>`:''}</div>`}

// role calculation card (data: role_profile.calc from fmptool.rating.roles._calc)
function roleCalcOpen(){const R=P.role_profile,C=R&&R.calc;if(!C)return;const G=R.group_label||R.group;
 const isLog=f=>f.startsWith('z_')&&f!=='z_entropy';
 const fv=(f,v)=>v==null?'–':isLog(f)?Math.exp(v).toFixed(2)+'× team':f.startsWith('s_')?(100*v).toFixed(1)+'%':v.toFixed(2);
 const sg=v=>v==null?'–':(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(2);
 const Z=Object.fromEntries(C.feats.map(a=>[a[0],a]));
 const feats=C.feats.map(([f,lab,v,m,sd,z])=>`<tr><td>${lab}${isLog(f)?' <span class="muted">vs team</span>':''}</td><td class="n">${fv(f,v)}</td><td class="n muted">${fv(f,m)}</td><td class="n"><b>${sg(z)}</b></td></tr>`).join('');
 const blended=R.blend_prev_min>0;
 const rows=C.recipes.map(([role,terms,thisS,used,gate,elig,pct,thr])=>{
  const t=terms.map(([f,s])=>{const z=Z[f][5];return z==null?'–':sg(s*z)}).join(' + ');
  const parts=terms.map(([f,s])=>`${s<0?'−':''}${(Z[f][1]).replace(/^Share of touches /,'touches ').replace(/^./,c=>c.toLowerCase())}`).join(', ');
  const poss=!gate?'<span class="muted">not open to his position</span>':C.am_slot&&elig&&used<C.tau?'yes (AM slot: always one of the two)':elig?'<b>yes</b>':`no (below ${C.tau})`;
  return `<tr class="${role===R.role?'on':''}"><td><b>${role}</b><div class="muted sm">${parts}</div></td><td class="n sm">(${t}) / ${terms.length}</td>
   <td class="n"><b>${sg(used)}</b>${blended&&thisS!=null&&Math.abs(thisS-used)>0.005?`<div class="muted sm">this season ${sg(thisS)}</div>`:''}</td><td class="nw">${poss}</td><td class="n">${gate&&pct!=null?ordn(pct):'n/a'}</td></tr>`}).join('');
 const el=C.recipes.filter(r=>r[5]).sort((a,b)=>b[6]-a[6]);
 const dec=R.fallback?`No role recipe reaches ${C.tau}, so he gets the standard role, <b>${C.standard}</b>.`:
  `Possible: ${el.map(r=>`${r[0]} (${ordn(r[6])})`).join(', ')}. The highest percentile wins: <b>${R.role}</b>.`;
 const css=`.rcx-back{position:fixed;inset:0;background:#18223166;z-index:1000;display:flex;align-items:center;justify-content:center;padding:16px}
.rcx{background:#fff;border-radius:16px;box-shadow:0 12px 40px #0004;width:min(760px,100%);max-height:92vh;overflow:auto;font-family:Inter,system-ui,sans-serif;color:#182231}
.rcx-head{display:flex;align-items:flex-start;gap:12px;padding:18px 20px 12px;border-bottom:1px solid #eee9da}
.rcx-name{font:800 18px 'Inter Tight',Inter,sans-serif}.rcx-sub{font-size:12.5px;color:#6b717c;margin-top:2px}
.rcx-x{margin-left:auto;border:0;background:none;font-size:22px;line-height:1;cursor:pointer;color:#6b717c}
.rcx-body{padding:6px 20px 18px}.rcx h4{margin:16px 0 6px;font-size:13.5px}.rcx h4 span{color:#FE6E3B;margin-right:6px}
.rcx table{width:100%;border-collapse:collapse;font-size:13px}.rcx th{text-align:left;font-size:11.5px;color:#8a8f99;font-weight:600;padding:4px 6px;border-bottom:1px solid #eee9da}
.rcx td{padding:6px;border-bottom:1px solid #f2eee2;vertical-align:top}.rcx td.n,.rcx th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.rcx .muted{color:#8a8f99}.rcx td.nw{white-space:nowrap}.rcx .sm{font-size:11.5px}.rcx tr.on td{background:#f7f4ea}
.rcx-dec{margin-top:12px;padding:10px 12px;background:#182231;color:#fff;border-radius:10px;font-size:13px;line-height:1.5}
.rcx-note{font-size:11.5px;color:#8a8f99;margin-top:12px;line-height:1.5}`;
 if(!document.getElementById('rcx-css')){const s=document.createElement('style');s.id='rcx-css';s.textContent=css;document.head.appendChild(s)}
 const close=()=>{const b=document.querySelector('.rcx-back');if(b)b.remove();document.removeEventListener('keydown',esc)};
 const esc=e=>{if(e.key==='Escape')close()};close();
 const b=document.createElement('div');b.className='rcx-back';b.onclick=e=>{if(e.target===b)close()};
 b.innerHTML=`<div class="rcx" role="dialog" aria-label="Role calculation"><div class="rcx-head"><div><div class="rcx-name">${P.name} · ${R.role}</div>
  <div class="rcx-sub">Compared with the ${C.pool} regular ${G} of ${L.league_name} this season</div></div><button class="rcx-x" aria-label="Close">×</button></div><div class="rcx-body">
  <h4><span>1</span>His style, compared with other regular ${G}</h4>
  <table><tr><th>Feature</th><th class="n">Him</th><th class="n">Average</th><th class="n">z</th></tr>${feats}</table>
  <h4><span>2</span>Score for each role</h4>
  <table><tr><th>Role · recipe</th><th class="n">Calculation</th><th class="n">Score</th><th>Possible?</th><th class="n">Percentile</th></tr>${rows}</table>
  <h4><span>3</span>Decision</h4><div class="rcx-dec">${dec}</div>
  <div class="rcx-note">z = (his value − average) / spread among the ${C.pool} regular ${G}. "vs team" features are his per 90 divided by his team's average per 90 (shown as a ratio, compared on a log scale); shares are of all his touches. A role's score is the average of its z-scores, a minus sign flips one. A role is possible when his position allows it and its score is at least ${C.tau}; percentile = share of regular ${G} with a lower score.${blended?` Scores also draw on ${R.blend_prev_min} minutes from last season until he reaches 900 minutes this season, so they can differ from the calculation (this season's value shown below the score).`:''}</div></div></div>`;
 document.body.appendChild(b);b.querySelector('.rcx-x').onclick=close;document.addEventListener('keydown',esc)}
function overview(){$('ov').innerHTML=`<div class="grid2"><div class="mc-card"><h3>Last 5 league matches${P.r&&P.r.roll5?` <span class="muted">· average ${P.r.roll5.toFixed(2)}</span>`:''}</h3>${last5()}</div>
 <div class="mc-card"><h3>Rating categories</h3>${cats()}</div></div>${roleCard()}<div class="mc-card" style="margin-top:14px"><h3>Season trend · ${L.league_name}</h3>${trend()}</div>`}

function statsTable(){const G={};for(const s of P.stats)(G[s[0]]=G[s[0]]||[]).push(s);
 return Object.entries(G).map(([g,rows])=>`<div class="mc-card"><h3>${g}</h3><table><tr><th>Stat</th><th>Per 90</th><th>Total</th><th style="width:38%">vs ${P.role} regulars</th></tr>`+
  rows.map(([_,lab,k,low,tot,p90,p])=>`<tr><td>${lab}${low?' <span class="muted" title="lower is better; the percentile is turned so higher = better">↓</span>':''}</td><td>${k==='pct'?'':fmtN(p90)}</td><td>${k==='n'&&tot!=null?Math.round(tot):fmtN(tot,k)}</td>
   <td><div class="pbar" style="margin:0"><div class="mc-bar"><i style="width:${p??0}%;background:${pctCol(p)}"></i></div><span class="pv">${p==null?'–':ordn(p)}</span></div></td></tr>`).join('')+'</table></div>').join('')}

// half=true: own half only (keeper panels), own goal at the bottom; extra = html under the pitch (goal mouth)
function pitch(inner,title,note,half,extra){const vb=half?'-1 50 70 57':'-1 -1 70 107';
 return `<div class="mc-card map"><h4>${title}</h4><svg viewBox="${vb}" class="ppitch" style="${half?'aspect-ratio:70/57':''}"><rect x="-1" y="-1" width="70" height="107" fill="var(--pitch,#eef2ea)"/>${inner}${LINES}</svg>${extra||''}<div class="cap">${note}</div></div>`}
const dot=(c,t)=>`<span style="color:${c}">●</span> ${t}`;
const p90=n=>P.usage&&P.usage.min?(90*n/P.usage.min).toFixed(n*90/P.usage.min>=10?0:1):'–';
const pcti=(a,b)=>b?Math.round(100*a/b)+'%':'–';
const pln=(x0,y0,x1,y1,c,w,extra)=>`<line x1="${SX(y0).toFixed(1)}" y1="${SY(x0).toFixed(1)}" x2="${SX(y1).toFixed(1)}" y2="${SY(x1).toFixed(1)}" stroke="${c}" stroke-width="${w}" ${extra||''}/>`;
const cir=(x,y,r,c,extra)=>`<circle cx="${SX(y).toFixed(1)}" cy="${SY(x).toFixed(1)}" r="${r}" fill="${c}" ${extra||''}/>`;
let HEAT='touches';                                       // touches | receptions (derived) - toggle on the first panel
function grid(G){const ny=G.length,nx=G[0].length,mx=Math.max(...G.flat())||1;let o='';
 for(let j=0;j<ny;j++)for(let i=0;i<nx;i++){const v=G[j][i]/mx;if(v<.04)continue;const x0=i*100/nx,y0=j*100/ny;
  o+=`<rect x="${SX(y0+100/ny).toFixed(2)}" y="${SY(x0+100/nx).toFixed(2)}" width="${(68/ny+.05).toFixed(2)}" height="${(105/nx+.05).toFixed(2)}" fill="${BLUE(Math.pow(v,.7))}"/>`}
 return o}
function heat(){const m=P.maps||{},rc=m.receptions,mode=rc&&P.role!=='GK'?HEAT:'touches';
 const seg=rc&&P.role!=='GK'?` <span class="seg mini"><button class="${mode==='touches'?'on':''}" onclick="HEAT='touches';season()">Touches</button><button class="${mode==='receptions'?'on':''}" onclick="HEAT='receptions';season()">Receptions</button></span>`:'';
 if(mode==='receptions')return pitch(grid(rc.grid),'Where he receives'+seg,`${rc.n} receptions (${p90(rc.n)} per 90) · derived: end of a teammate's completed open-play pass when he has the next action · attacking upwards`);
 if(!m.grid)return pitch('','Touches'+seg,'No touches.');
 return pitch(grid(m.grid),'Touches'+seg,`${m.n} on-ball actions · attacking upwards`)}
function shotmap(){const S=(P.maps||{}).shots||[];const c={goal:'#2f9e6a',saved:'#2a5ca8',off:'#b9bcc4',blocked:'#e8853a',og:'#999'};
 const o=S.map(([x,y,xg,out,pen])=>`<circle cx="${SX(y)}" cy="${SY(x)}" r="${(1+Math.sqrt(xg)*4).toFixed(2)}" fill="${c[out]}" fill-opacity=".8" stroke="#fff" stroke-width=".3"><title>${out}${pen?' (penalty)':''} · xG ${xg}</title></circle>`).join('');
 const n=k=>S.filter(s=>s[3]===k).length;
 return pitch(o,'Shots',S.length?`${S.length} shots · <span style="color:${c.goal}">●</span> goal ${n('goal')} · <span style="color:${c.saved}">●</span> saved ${n('saved')} · <span style="color:${c.blocked}">●</span> blocked ${n('blocked')} · ● off ${n('off')} · size = xG`:'No shots.')}
function chances(){const K=(P.maps||{}).key_passes||[];
 const o=K.map(([x0,y0,x1,y1,a])=>`<line x1="${SX(y0)}" y1="${SY(x0)}" x2="${SX(y1)}" y2="${SY(x1)}" stroke="${a?'#2f9e6a':'#2a5ca8'}" stroke-width="${a?1:.6}" opacity=".85"/><circle cx="${SX(y1)}" cy="${SY(x1)}" r=".9" fill="${a?'#2f9e6a':'#2a5ca8'}"/>`).join('');
 return pitch(o,'Chances created',K.length?`${K.length} key passes, ${K.filter(k=>k[4]).length} assists (green) · line from pass to receiver`:'No key passes.')}
// ---- role-specific panels (data: fmptool/rating/profile.py _role_maps)
const DCOL={T:'#2a5ca8',I:'#2f9e6a',B:'#d39b1c',C:'#8a8f99',R:'#7fa7dc'},DLAB={T:'tackles won',I:'interceptions',B:'blocks',C:'clearances',R:'recoveries'};
function defActions(){const D=(P.maps||{}).def||[];if(!D.length)return pitch('','Defensive actions','No defensive actions.');
 const xs=D.map(d=>d[0]).sort((a,b)=>a-b),med=xs[Math.floor(xs.length/2)],n=k=>D.filter(d=>d[2]===k).length;
 const o=D.map(([x,y,k])=>cir(x,y,1.1,DCOL[k],'fill-opacity=".85" stroke="#fff" stroke-width=".25"')).join('')+
  `<line x1="0" x2="68" y1="${SY(med).toFixed(1)}" y2="${SY(med).toFixed(1)}" stroke="#182231" stroke-width=".5" stroke-dasharray="1.5 1"/><text x="66.5" y="${(SY(med)-1.2).toFixed(1)}" font-size="2.8" text-anchor="end" fill="#182231">median ${Math.round(med*1.05)} m</text>`;
 return pitch(o,'Defensive actions',`${D.length} actions (${p90(D.length)} per 90) · ${Object.keys(DCOL).map(k=>dot(DCOL[k],DLAB[k]+' '+n(k))).join(' · ')} · dashed line = median height from his own goal`)}
function duels(){const D=(P.maps||{}).duels||[];if(!D.length)return pitch('','Duels','No duels.');
 const W='#2f9e6a',Lc='#d9534f',f=(k,w)=>D.filter(d=>d[2]===k&&(w==null||d[3]===w)).length;
 const o=D.map(([x,y,k,w])=>k==='a'?`<rect x="${(SX(y)-1).toFixed(1)}" y="${(SY(x)-1).toFixed(1)}" width="2" height="2" transform="rotate(45 ${SX(y).toFixed(1)} ${SY(x).toFixed(1)})" fill="${w?W:Lc}" fill-opacity=".85"/>`:cir(x,y,1.1,w?W:Lc,'fill-opacity=".85"')).join('');
 return pitch(o,'Duels',`${dot(W,'won')} · ${dot(Lc,'lost')} · ● ground (tackles) ${f('g',1)}/${f('g')} won (${pcti(f('g',1),f('g'))}) · ◆ aerial ${f('a',1)}/${f('a')} won (${pcti(f('a',1),f('a'))}) · being dribbled past is not recorded`)}
function progression(){const D=(P.maps||{}).prog||[];if(!D.length)return pitch('','Progression','No progressive passes or carries.');
 const n=k=>D.filter(d=>d[4]===k).length,C={p:'#2a5ca8',l:'#7fa7dc',c:'#FE6E3B'};
 const o=D.map(([x0,y0,x1,y1,k])=>pln(x0,y0,x1,y1,C[k],k==='l'?.45:.6,`opacity=".8"${k==='c'?' stroke-dasharray="1.2 .8"':''}`)+cir(x1,y1,.6,C[k])).join('');
 return pitch(o,'Progression',`Open play, completed · ${dot(C.p,'passes '+(n('p')+n('l'))+' ('+p90(n('p')+n('l'))+' per 90)')}, of which ${dot(C.l,'long (30 m+) '+n('l'))} · ${dot(C.c,'carries '+n('c')+' ('+p90(n('c'))+' per 90)')} · progressive = at least 25% and 5 m closer to goal`)}
function crossesEntries(){const X=(P.maps||{}).crosses||[],E=(P.maps||{}).entries||[];if(!X.length&&!E.length)return pitch('','Crosses and final-third entries','None.');
 const ok=X.filter(c=>c[4]).length;
 const o=E.map(([x0,y0,x1,y1,k])=>pln(x0,y0,x1,y1,'#7fa7dc',.4,`opacity=".7"${k==='c'?' stroke-dasharray="1.2 .8"':''}`)).join('')+
  X.map(([x0,y0,x1,y1,c])=>pln(x0,y0,x1,y1,c?'#2f9e6a':'#b9bcc4',c?.7:.5,'opacity=".9"')+cir(x1,y1,.7,c?'#2f9e6a':'#b9bcc4')).join('');
 return pitch(o,'Crosses and final-third entries',`Open play · crosses ${X.length} (${p90(X.length)} per 90), ${dot('#2f9e6a','accurate '+ok)} (${pcti(ok,X.length)}) · ${dot('#b9bcc4','missed')} · ${dot('#7fa7dc','final-third entries '+E.length+' ('+p90(E.length)+' per 90)')}, dashed = carries`)}
function ballWinning(){const D=(P.maps||{}).regains||[];if(!D.length)return pitch('','Ball winning','No regains.');
 const s=D.filter(d=>d[2]).length,hi=D.filter(d=>d[0]>=50).length;
 const o=D.filter(d=>!d[2]).map(([x,y])=>cir(x,y,1,'#2a5ca8','fill-opacity=".7"')).join('')+D.filter(d=>d[2]).map(([x,y])=>cir(x,y,1.5,'#FE6E3B','stroke="#fff" stroke-width=".3"')).join('');
 return pitch(o,'Ball winning',`${D.length} regains (${p90(D.length)} per 90): recoveries, interceptions, tackles won · ${pcti(hi,D.length)} in the opponent half · ${dot('#FE6E3B','followed by a team shot within 10 s: '+s)}`)}
// keepers (own goal at the bottom)
function shotsFaced(){const F=(P.maps||{}).faced||[];if(!F.length)return pitch('','Shots on target faced','No shots on target faced.',true);
 const G='#d9534f',S='#2a5ca8',np=F.filter(f=>!f[4]),ps=np.reduce((a,f)=>a+f[2],0)/100,gl=np.filter(f=>f[3]).length,prev=ps-gl;
 const o=F.map(([x,y,p,g,pen])=>cir(x,y,(.8+Math.sqrt(p/100)*3).toFixed(2),g?G:S,`fill-opacity=".8" stroke="#fff" stroke-width=".3"><title>${g?'goal':'saved'}${pen?' (penalty)':''} · post-shot xG ${(p/100).toFixed(2)}</title></circle`)).join('');
 // goal mouth as seen by the shooter: Opta goal-mouth y 45.2-54.8 = posts, z 38 ~ crossbar
 const gm=F.filter(f=>f[5]!=null&&f[6]!=null),X=y=>(54.8-y)/9.6*100,Z=z=>32-Math.min(z,45)/38*24;
 const mouth=`<svg viewBox="-12 0 124 36" class="gmouth"><rect x="0" y="8" width="100" height="24" fill="none" stroke="#182231" stroke-width="1.2"/><line x1="-12" x2="112" y1="32" y2="32" stroke="#c9ccd2"/>`+
  gm.map(([,,p,g,,y,z])=>`<circle cx="${X(y).toFixed(1)}" cy="${Z(z).toFixed(1)}" r="${(1.2+Math.sqrt(p/100)*3).toFixed(1)}" fill="${g?G:S}" fill-opacity=".8"/>`).join('')+`</svg>`;
 return pitch(o,'Shots on target faced',`${dot(S,'saved')} · ${dot(G,'goal')} · size = post-shot xG · non-penalty: ${gl} goals from ${ps.toFixed(1)} post-shot xG → <b>${prev>=0?'+':''}${prev.toFixed(1)}</b> goals prevented (noisy over one season) · goal mouth as seen by the shooter`,true,mouth)}
function boxCommand(){const C=(P.maps||{}).command||[],X=(P.maps||{}).crosses_faced||[];
 if(!C.length&&!X.length)return pitch('','Box command','No claims or sweeper actions.',true);
 const K={C:'#2f9e6a',P:'#d39b1c',S:'#2a5ca8',W:'#FE6E3B'},n=k=>C.filter(c=>c[2]===k).length,sw=C.filter(c=>c[2]==='W');
 const avg=sw.length?sw.reduce((a,[x,y])=>a+Math.hypot(x*1.05,(y-50)*.68),0)/sw.length:null;
 const o=X.map(([x,y])=>cir(x,y,.6,'#b9bcc4','fill-opacity=".7"')).join('')+C.map(([x,y,k])=>cir(x,y,1.2,K[k],'stroke="#fff" stroke-width=".3"')).join('');
 return pitch(o,'Box command',`${dot(K.C,'claims '+n('C'))} · ${dot(K.P,'punches '+n('P'))} · ${dot(K.S,'smothers '+n('S'))} · ${dot(K.W,'sweeper actions '+n('W'))}${avg?' (avg '+Math.round(avg)+' m from goal)':''} · ${dot('#b9bcc4','crosses into his box '+X.length)} → claimed or punched ${pcti(n('C')+n('P'),X.length)}`,true)}
function distribution(){const D=(P.maps||{}).dist||[];if(!D.length)return pitch('','Distribution','No passes.');
 const sh=d=>d[2]<100/3,S=D.filter(sh),Lg=D.filter(d=>!sh(d)),gk=D.filter(d=>d[5]),gks=gk.filter(sh);
 const okp=A=>pcti(A.filter(d=>d[4]).length,A.length);
 // end points only (a line per pass is unreadable at 30+ a match); goal kicks drawn as rings
 const o=D.map(([x0,y0,x1,y1,ok,g])=>{const c=!ok?'#d9534f':x1<100/3?'#2a5ca8':'#7fa7dc';
  return g?cir(x1,y1,1,'none',`stroke="${c}" stroke-width=".45"`):cir(x1,y1,.75,c,'fill-opacity=".7"')}).join('');
 return pitch(o,'Distribution',`${D.length} passes, goal kicks and throws, where each one ended · ${dot('#2a5ca8','short (in his own third) '+pcti(S.length,D.length))}, completed ${okp(S)} · ${dot('#7fa7dc','longer')}, completed ${okp(Lg)} · ${dot('#d9534f','failed')} · ○ goal kicks: ${pcti(gks.length,gk.length)} played short`)}
function topRow(){const r=P.role;
 if(r==='GK')return shotsFaced()+boxCommand()+distribution();
 if(r==='CB')return defActions()+duels()+progression();
 if(r==='FB')return defActions()+duels()+crossesEntries();
 if(r==='DM'||r==='CM')return heat()+progression()+ballWinning();
 if(r==='AM')return heat()+progression()+chances();
 return heat()+shotmap()+chances()}
function season(){$('se').innerHTML=`<div class="maps3">${topRow()}</div><div class="grid2 stats">${statsTable()}</div>
 <div class="note" style="margin-top:8px">${L.league_name} only · percentile among ${L.league_name} ${P.role} regulars (same pool as the ratings), higher = better · xG and xA from Squadra's own model (no freeze frames)</div>`}

function matches(){const byD=Object.fromEntries(C.matches.map(m=>[m.date,m]));const lm=Object.fromEntries(P.league_matches.map(m=>[m[0],m]));
 const rows=C.matches.map(c=>({date:c.date,comp:L.league_name,c,m:lm[c.date]}));
 for(const e of P.europe_matches)rows.push({date:e[0],comp:e[1],e});rows.sort((a,b)=>a.date<b.date?1:-1);
 $('ma').innerHTML=`<div class="mc-card"><h3>Matches · ${L.season_label}</h3><table><tr><th>Date</th><th>Competition</th><th>Match</th><th>Score</th><th></th><th>Min</th><th>Rating</th></tr>`+
  rows.map(r=>{if(r.e){let [d,cp,h,a,sc,mi,st]=r.e;if(h===C.key)h=C.name;if(a===C.key)a=C.name;return `<tr><td class="muted">${d}</td><td><span class="tag">${cp}</span></td><td>${h} – ${a}</td><td class="score">${sc}</td><td></td><td>${mi}'${st?'':' <span class="muted">sub</span>'}</td><td>${RB(null)}</td></tr>`}
   const c=r.c,m=r.m;return `<tr${m?'':' class="up"'}><td class="muted">${c.date}</td><td><span class="tag">${L.league_name}</span></td><td>${c.ha==='H'?C.name+' – '+c.opp:c.opp+' – '+C.name}</td><td class="score">${c.ha==='H'?c.score:c.score.split('-').reverse().join('-')}</td><td><span class="f f${c.res}">${c.res}</span></td>
    <td>${m?m[2]+"'"+(m[3]?'':' <span class="muted">sub</span>'):'<span class="muted">did not play</span>'}</td><td>${m?rbCell(c.date,m[4]):''}</td></tr>`}).join('')+
  `</table><div class="note">League matches with Squadra match ratings (3–10, 6.8 ≈ average); European matches with minutes only - ratings are league-only</div></div>`}

function render(){header();overview();season();matches()}
document.querySelector('.mc-tabs').addEventListener('click',e=>{const t=e.target.closest('a');if(!t)return;
 document.querySelectorAll('.mc-tabs a').forEach(a=>a.classList.toggle('on',a===t));['ov','se','ma'].forEach(k=>$(k).hidden=k!==t.dataset.t)});
window.addEventListener('hashchange',boot);boot().catch(e=>{$('pl-name').textContent='Could not load this player';console.error(e)});
