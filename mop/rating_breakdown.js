/* Squadra · match rating breakdown (club page line-ups, player page). Data: clubs/<club>.ratings.json
   matches[date].players[i][5] = breakdown row (breakdown_cols), typical[role group] = a median-level match of the role
   (reference 2021/22-2024/25). Bars = category value minus the typical match, so they add up to the gap between the
   player's match value and a typical one; that gap's percentile among the role's matches gives the rating. */
(function(){
const ROLE={GK:'goalkeeper',CB:'centre-back',FB:'full-back',DM:'defensive midfielder',CM:'central midfielder',AM:'attacking midfielder',W:'winger',ST:'striker'};
const CATS=[['Shooting','shooting','shooting_m'],['Passing','passing','passing_m'],['Dribbling','dribbling','dribbling'],['Defending','defending','defending'],['Goalkeeping','goalkeeping','goalkeeping_m'],['Errors','errors','errors'],['Goals conceded','goals_conceded','goals_conceded']];
const SCALE=0.4;   // bar half-width in VAEP goals; longer bars are clipped and keep their number
const rcls=v=>v<6?'rb1':v<6.5?'rb2':v<7?'rb3':v<8?'rb4':'rb5';
const f2=v=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(2);
const pl=(n,w)=>`${n} ${w}${n===1?'':'s'}`;
const css=`.rbx-back{position:fixed;inset:0;background:#18223166;z-index:1000;display:flex;align-items:center;justify-content:center;padding:16px}
.rbx{background:#fff;border-radius:16px;box-shadow:0 12px 40px #0004;width:min(460px,100%);max-height:92vh;overflow:auto;font-family:Inter,system-ui,sans-serif;color:#182231}
.rbx-head{display:flex;gap:14px;align-items:center;padding:18px 18px 12px;border-bottom:1px solid #eee9da}
.rbx-face{width:54px;height:54px;border-radius:50%;overflow:hidden;background:#eef0ea;flex:none;display:grid;place-items:center;font-weight:800;color:#8a8f86}
.rbx-face img{width:54px;height:54px;object-fit:cover;object-position:top}
.rbx-name{font:800 18px 'Inter Tight',Inter,sans-serif}
.rbx-sub{font-size:12.5px;color:#6b717c;margin-top:2px}
.rbx-x{margin-left:auto;align-self:flex-start;border:0;background:none;font-size:22px;line-height:1;cursor:pointer;color:#6b717c}
.rbx-body{padding:14px 18px 16px}
.rbx-t{display:flex;align-items:center;gap:10px;font-weight:700;margin-bottom:10px}
.rbx-t .rb{font-size:16px;padding:4px 9px;border-radius:7px;color:#fff;font-weight:800}
.rbx .rb1{background:#d9534f}.rbx .rb2{background:#e8853a}.rbx .rb3{background:#d39b1c}.rbx .rb4{background:#2f9e6a}.rbx .rb5{background:#2a5ca8}
.rbx-axis{display:grid;grid-template-columns:96px 1fr 52px;font-size:11px;color:#9aa0aa;margin:0 0 2px}
.rbx-axis span:nth-child(2){display:flex;justify-content:space-between}
.rbx-row{display:grid;grid-template-columns:96px 1fr 52px;align-items:center;gap:0;padding:5px 0}
.rbx-row .lab{font-size:14px}
.rbx-row .val{text-align:right;font-size:12.5px;font-variant-numeric:tabular-nums;color:#3b4250}
.rbx-bar{position:relative;height:12px;background:#f0f1f3;border-radius:6px;margin:0 8px}
.rbx-bar:after{content:'';position:absolute;left:50%;top:-2px;bottom:-2px;width:3px;margin-left:-1.5px;background:#a5aab3;border-radius:2px}
.rbx-bar i{position:absolute;top:0;bottom:0;border-radius:3px}
.rbx-sup{grid-column:2/4;font-size:11.5px;color:#8a8f99;margin:-1px 8px 2px}
.rbx-chain{margin-top:12px;padding:10px 12px;background:#f7f4ea;border-radius:10px;font-size:12.5px;line-height:1.5}
.rbx-note{font-size:11.5px;color:#8a8f99;margin-top:10px;line-height:1.45}
.rbclick{cursor:pointer}.rbclick:hover{filter:brightness(1.08);box-shadow:0 0 0 2px #18223133;border-radius:5px}`;
function injectCss(){if(document.getElementById('rbx-css'))return;const s=document.createElement('style');s.id='rbx-css';s.textContent=css;document.head.appendChild(s)}
function close(){const b=document.querySelector('.rbx-back');if(b)b.remove();document.removeEventListener('keydown',esc)}
function esc(e){if(e.key==='Escape')close()}
/* o: {name, face (html), role, rating, minutes, date, opp, ha, score, league, row (breakdown row), cols, typical} */
window.rbOpen=function(o){injectCss();close();
 const B={};(o.cols||[]).forEach((c,i)=>B[c]=o.row?o.row[i]:null);
 const T=(o.typical||{})[o.role]||{};
 const cats=CATS.filter(([,k])=>(k!=='goalkeeping'||o.role==='GK')&&(k!=='errors'||B.err_n>0)).map(([lab,k,tk])=>[lab,(B[k]||0)-(T[tk]||0),k]);
 const sup={shooting:B.shots?`${pl(B.goals||0,'goal')} · ${pl(B.shots,'shot')} · xG ${(B.xg||0).toFixed(2)}`:'',
            passing:(B.assists||B.xa)?`${pl(B.assists||0,'assist')} · xA ${(B.xa||0).toFixed(2)}`:'',
            dribbling:[(B.takeon_won_n||B.takeon_lost_n)?`take-ons ${B.takeon_won_n||0}/${(B.takeon_won_n||0)+(B.takeon_lost_n||0)}`:'',B.disp_n?`dispossessed ${B.disp_n}`:'',B.foul_won_n?`${pl(B.foul_won_n,'foul')} won`:''].filter(Boolean).join(' · '),
            defending:[(B.tackle_won_n||B.tackle_lost_n)?`tackles won ${B.tackle_won_n||0}/${(B.tackle_won_n||0)+(B.tackle_lost_n||0)}`:'',(B.aerial_won_n||B.aerial_lost_n)?`aerials ${B.aerial_won_n||0}/${(B.aerial_won_n||0)+(B.aerial_lost_n||0)}`:'',B.dp_n?`dribbled past ${B.dp_n===1?'once':B.dp_n+' times'}`:'',B.foul_comm_n?`${pl(B.foul_comm_n,'foul')}`:'',B.pen_foul_n?(B.pen_foul_n===1?'gave away a penalty':`gave away ${B.pen_foul_n} penalties`):'',B.yellow_n?'yellow card':'',B.red_n?'red card':''].filter(Boolean).join(' · '),
            goals_conceded:`${B.ga_on?pl(B.ga_on,'goal'):'no goals'} conceded while on the pitch`,
            errors:B.err_n?`${pl(B.err_n,'error')} leading to ${B.err_goal_n?(B.err_goal_n===B.err_n?(B.err_n===1?'a goal':'goals'):`a shot or goal (${B.err_goal_n} goal${B.err_goal_n===1?'':'s'})`):(B.err_n===1?'a shot':'shots')}`:'',
            goalkeeping:o.role==='GK'?`${pl(B.conceded||0,'goal')} conceded · post-shot xG faced ${(B.psxg_faced||0).toFixed(2)}`:''};
 const rows=cats.map(([lab,d,k])=>{const w=Math.min(Math.abs(d),SCALE)/SCALE*50;
  const col=d>=0?(d>0.02?'#2f9e6a':'#8ccf9f'):(d<-0.02?'#d9534f':'#eea6a3');
  return `<div class="rbx-row"><span class="lab">${lab}</span><div class="rbx-bar"><i style="${d>=0?`left:50%`:`right:50%`};width:${w}%;background:${col}"></i></div><span class="val">${f2(d)}</span>
   ${sup[k]?`<div class="rbx-sup">${sup[k]}</div>`:''}</div>`}).join('');
 const gap=(B.total||0)-(T.total||0),rn=ROLE[o.role]||o.role,pct=B.pct==null?null:Math.round(B.pct*100);
 const back=document.createElement('div');back.className='rbx-back';
 back.innerHTML=`<div class="rbx" role="dialog" aria-label="Rating breakdown"><div class="rbx-head"><div class="rbx-face">${o.face||''}</div>
  <div><div class="rbx-name">${o.name}</div><div class="rbx-sub">${o.ha==='H'?'vs':'at'} ${o.opp||''}${o.score?` · ${o.score}`:''} · ${o.date} · ${o.minutes}' · ${rn}</div></div>
  <button class="rbx-x" aria-label="Close">×</button></div>
  <div class="rbx-body"><div class="rbx-t"><span class="rb ${rcls(o.rating)}">${Number(o.rating).toFixed(1)}</span>Rating breakdown</div>
  <div class="rbx-axis"><span>Impact</span><span><b>−</b><b>0</b><b>+</b></span><span></span></div>${rows}
  <div class="rbx-chain">Match value <b>${(B.total||0).toFixed(2)}</b> vs a typical ${rn} match <b>${(T.total||0).toFixed(2)}</b> (<b>${f2(gap)}</b>)
   ${pct!=null?` → better than <b>${pct}%</b> of ${rn} matches`:''} → <b>${Number(o.rating).toFixed(1)}</b></div>
  <div class="rbx-note">Impact = the player's value in each category minus a typical (median-rated) ${rn} match, in goals added (VAEP: change in the chance of scoring minus the chance of conceding). Shooting includes goals and misses, passing the assist bonus; dribbling counts take-ons, dispossessions and fouls won; defending counts tackles, aerials, clearances, being dribbled past, fouls and cards; errors cost part of the shot they led to; goals conceded while he was on the pitch count most for defenders and keepers. Weights fitted to SofaScore's ratings. ${o.league||''} matches only.</div></div></div>`;
 back.addEventListener('click',e=>{if(e.target===back||e.target.closest('.rbx-x'))close()});
 document.addEventListener('keydown',esc);document.body.appendChild(back)};
})();
