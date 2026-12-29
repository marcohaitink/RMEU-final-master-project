/* Model of Play pitch maps (heat maps, zones, pass / carry roses, plotted sets), shared by the club page (club.js) and
 * the opponent report builder (builder.js). Needs the globals DATA (league.json with the opened clubs merged in) and cur. */
const FINEDATA={};
const deq=f=>f.q.map(r=>r.map(v=>v/999*f.s));
let mapMode='team'; const ZOOM={}; const FINE={};
const SECTIONS=[
 ['Attack',3,[['passes','Passes','',2],['carries','Carries','',2],
   ['goalkicks','Goal kicks','Landing points · long: lines (dark = completed) · short: dots',1],
   ['touches','Touches','Open-play touches · attacking half',1,'half'],
   ['crosses','Crosses','Origins · lines: completed (dark) / not (light)',1,'half'],['shots','Shots','Open play · size = xG · filled = goal',1,'half']]],
 ['Defence',3,[['regains','Regains','Open-play ball wins',1],['defence','Defensive actions','Tackles, interceptions, challenges, blocks, fouls · band = median height ± 10 m',1],
   ['conceded','Shots conceded','Opponents\' open-play shots · size = xG · filled = goal',1]]],
 ['Set pieces',3,[['corners','Corners','Where deliveries end · lines from the corner flag',0],
   ['freekicks','Free kicks','Opponent half · blue line = into the box · grey = other · ★ = direct shot',0],
   ['spshots','Set-piece shots','Size = xG · filled = goal · colour = origin',0]]]];
const SX=y=>68*(1-y/100), SY=x=>105*(1-x/100);
const PG=`<rect x=".5" y=".5" width="67" height="104"/><line x1=".5" y1="52.5" x2="67.5" y2="52.5"/><circle cx="34" cy="52.5" r="9.15"/>
 <rect x="13.85" y=".5" width="40.3" height="16.5"/><rect x="24.85" y=".5" width="18.3" height="5.5"/>
 <rect x="13.85" y="88" width="40.3" height="16.5"/><rect x="24.85" y="99" width="18.3" height="5.5"/>`.replace(/<(rect|line|circle) /g,'<$1 vector-effect="non-scaling-stroke" ');
const LINES=`<g fill="none" stroke="#fff" stroke-width="2.8" opacity=".6" pointer-events="none">${PG}</g><g fill="none" stroke="var(--pline)" stroke-width="1.3" pointer-events="none">${PG}</g>`;
const BLUE=v=>{const a=[239,243,255],b=[8,48,107];return `rgb(${a.map((x,i)=>Math.round(x+(b[i]-x)*v)).join(',')})`};
const LX=[100,66.7,33.3,0], TX=[0,100/6,200/6,50,400/6,500/6,100], NB=6;
const LANE_N=['Left lane','Centre lane','Right lane'], THIRD_N=['Own box area','Defensive third','Own-half midfield','Opponent-half midfield','Attacking third (outside the box)','Opponent box area'];
const ZN=(i,j)=>3*i+j+1;
const zoneBox=(i,j)=>{const x0=SX(LX[j]),x1=SX(LX[j+1]),y0=SY(TX[i+1]),y1=SY(TX[i]);return [x0,y0,x1-x0,y1-y0]};
function cells(d,nx,ny,box){let out='';const cw=68/ny,ch=105/nx;
 const inb=(i,j)=>{if(!box)return true;const x=68-(j+.5)*cw,y=105-(i+.5)*ch;return x>=box[0]&&x<=box[0]+box[2]&&y>=box[1]&&y<=box[1]+box[3]};
 let mx=0;for(let i=0;i<nx;i++)for(let j=0;j<ny;j++)if(inb(i,j))mx=Math.max(mx,Math.abs(d[i][j]));mx=mx||1;
 for(let i=0;i<nx;i++)for(let j=0;j<ny;j++){if(!inb(i,j))continue;const v=d[i][j]/mx;if(Math.abs(v)<.05)continue;
  const fill=mapMode==='diff'?`rgba(${v>0?'33,102,172':'191,129,45'},${(Math.pow(Math.abs(v),.8)*.85).toFixed(2)})`:BLUE(Math.pow(v,.75));
  out+=`<rect x="${(68-(j+1)*cw).toFixed(2)}" y="${(105-(i+1)*ch).toFixed(2)}" width="${(cw+.06).toFixed(2)}" height="${(ch+.06).toFixed(2)}" fill="${fill}"/>`}
 return out}
function fine(t,k){const key=cur+'|'+k;if(FINE[key])return FINE[key];return FINE[key]=deq(FINEDATA[cur][k])}
function heatFor(t,k,box){if(box){const g=fine(t,k),L=DATA.league_fine[k];const d=mapMode==='diff'?g.map((r,i)=>r.map((v,j)=>v-L[i][j])):g;return cells(d,72,48,box)}
 const g=t.maps.grids[k],L=DATA.league_maps[k];const d=mapMode==='diff'?g.map((r,i)=>r.map((v,j)=>v-L[i][j])):g;return cells(d,g.length,g[0].length,null)}
const GRIDL=`<g stroke="#1d2b4f" stroke-width=".35" stroke-dasharray="1.2 1" opacity=".7" pointer-events="none">
  <line x1="${SX(66.7)}" y1="0" x2="${SX(66.7)}" y2="105"/><line x1="${SX(33.3)}" y1="0" x2="${SX(33.3)}" y2="105"/>
  ${TX.slice(1,-1).map(x=>`<line x1="0" y1="${SY(x)}" x2="68" y2="${SY(x)}"/>`).join('')}</g>`;
function zoneLayer(k,z,lz,half){let o=GRIDL;
 for(let i=half?3:0;i<NB;i++)for(let j=0;j<3;j++){const [bx,by,bw,bh]=zoneBox(i,j),cx=bx+bw/2,cy=by+bh/2;
  o+=`<text x="${(bx+bw-1).toFixed(1)}" y="${(by+3).toFixed(1)}" text-anchor="end" font-size="2.6" fill="#5b6b86" pointer-events="none">${ZN(i,j)}</text>`;
  const v=mapMode==='diff'?z[i][j]-lz[i][j]:z[i][j], txt=mapMode==='diff'?(v>0?'+':'')+v.toFixed(1):v.toFixed(0)+'%';
  o+=`<text x="${cx.toFixed(1)}" y="${(cy+1.3).toFixed(1)}" text-anchor="middle" font-size="3.6" font-weight="700" fill="#0b1f44" stroke="#fff" stroke-width="1.1" paint-order="stroke" pointer-events="none">${txt}</text>
   <rect class="zhit" x="${bx}" y="${by}" width="${bw}" height="${bh}" onclick="zoomTo('${k}',${i},${j})"><title>Zone ${ZN(i,j)} · ${LANE_N[j]} · ${THIRD_N[i]}: click to zoom</title></rect>`}
 return o}
function totals(z,lz,half){const f=v=>mapMode==='diff'?(v>0?'+':'')+v.toFixed(1):v.toFixed(0)+'%';
 const lane=j=>[0,1,2,3,4,5].reduce((s,i)=>s+z[i][j]-(mapMode==='diff'?lz[i][j]:0),0), q=i=>z[i].reduce((s,v,j)=>s+v-(mapMode==='diff'?lz[i][j]:0),0);
 return `<div class="tot"><span>Lanes</span> L <b>${f(lane(0))}</b> · C <b>${f(lane(1))}</b> · R <b>${f(lane(2))}</b></div>
  <div class="tot"><span>Bands</span> ${(half?[3,4,5]:[0,1,2,3,4,5]).map(i=>`${i+1} <b>${f(q(i))}</b>`).join(' · ')}${half?` · rest <b>${f(q(0)+q(1)+q(2))}</b>`:''} <span style="width:auto">(${half?'6 = opponent box area':'own goal → attack'})</span></div>`}
function zoneInfo(t,k,i,j){const z=t.maps.zones[k][i][j],lz=DATA.league_zones[k][i][j],pmT=t.maps.zpm[k][i][j],n=Math.round(pmT*t.maps.nev);
const pmL=DATA.league_zpm[k][i][j];
 return `<div class="zinfo"><b>Zone ${ZN(i,j)} · ${LANE_N[j]} · ${THIRD_N[i]}</b><br>${z.toFixed(1)}% of the team's events (league ${lz.toFixed(1)}%) ·
  ${pmT.toFixed(pmT<10?1:0)} per match (league ${pmL.toFixed(pmL<10?1:0)}) · ${n} in total<br><a href="#" onclick="zoomTo('${k}');return false">← back to the full pitch</a></div>`}
const dots=(arr,col,s)=>arr.map(([a,b,g,z])=>`<circle cx="${SX(b)}" cy="${SY(a)}" r="${((.6+Math.sqrt(g)*4.2)/s).toFixed(2)}" fill="${z?col:'none'}" fill-opacity=".9" stroke="${col}" stroke-width=".35" vector-effect="non-scaling-stroke" opacity=".85"/>`).join('');
const SPCOL={'corner':'#2166ac','free kick':'#4393c3','direct FK':'#08306b','throw-in':'#9ecae1'};
const ln=(a,b,x,y,col,w,op)=>`<line x1="${SX(b)}" y1="${SY(a)}" x2="${SX(y)}" y2="${SY(x)}" stroke="${col}" stroke-width="${w}" opacity="${op}" vector-effect="non-scaling-stroke"/>`;
const DIRN=['forward','forward-left','forward-left','left','back-left','back-left','back','back-right','back-right','right','forward-right','forward-right'];
function wedge(cx,cy,r,s){const a=(30*s-15)*Math.PI/180,b=(30*s+15)*Math.PI/180,P=t=>[cx-r*Math.sin(t),cy-r*Math.cos(t)];
 const [x1,y1]=P(a),[x2,y2]=P(b);return `M${cx.toFixed(2)},${cy.toFixed(2)}L${x1.toFixed(2)},${y1.toFixed(2)}A${r.toFixed(2)},${r.toFixed(2)} 0 0 0 ${x2.toFixed(2)},${y2.toFixed(2)}Z`}
function flowPanel(t,FLOWK){const R=t.maps.rose[FLOWK],LR=DATA.league_rose[FLOWK],zm=ZOOM[FLOWK],box=zm?zoneBox(zm[0],zm[1]):null,sc=box?Math.min(68/box[2],105/box[3]):1;
 const mx=Math.max(...R.pm.flat(2),...LR.pm.flat(2))||1, mxS=Math.max(...R.share.flat())||1;
 let body='';
 for(let i=0;i<NB;i++)for(let j=0;j<3;j++){const [bx,by,bw,bh]=zoneBox(i,j),cx=bx+bw/2,cy=by+bh/2+.6,Rm=Math.min(bw,bh)*.42;
  const sh=R.share[i][j],d=sh-LR.share[i][j];
  const fill=mapMode==='diff'?`rgba(${d>0?'33,102,172':'191,129,45'},${Math.min(.55,Math.abs(d)/6*.55).toFixed(2)})`:BLUE(sh/mxS*.45);
  body+=`<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="${fill}"/><circle cx="${cx}" cy="${cy}" r="${Rm.toFixed(2)}" fill="#ffffffb3"/>`;
  const v=R.pm[i][j],dom=v.indexOf(Math.max(...v));
  v.forEach((n,s)=>{if(n<=0)return;body+=`<path d="${wedge(cx,cy,Rm*Math.sqrt(n/mx),s)}" fill="${s===dom?'#08306b':'#9ecae1'}" stroke="#fff" stroke-width=".15"/>`});
  if(mapMode==='diff'){const pts=LR.pm[i][j].map((n,s)=>{const r=Rm*Math.sqrt(n/mx),a=30*s*Math.PI/180;return `${(cx-r*Math.sin(a)).toFixed(2)},${(cy-r*Math.cos(a)).toFixed(2)}`});
   body+=`<polygon points="${pts.join(' ')}" fill="none" stroke="#c46a00" stroke-width="1.4" stroke-dasharray="3 2" vector-effect="non-scaling-stroke"/>`}
  const lab=mapMode==='diff'?(d>0?'+':'')+d.toFixed(1):sh.toFixed(0)+'%';
  body+=`<text x="${bx+1/sc}" y="${by+3.2/sc}" font-size="${(2.7/sc).toFixed(2)}" font-weight="700" fill="#0b1f44" stroke="#fff" stroke-width=".7" paint-order="stroke" pointer-events="none">${lab}</text>
   <text x="${bx+bw-1/sc}" y="${by+3.2/sc}" text-anchor="end" font-size="${(2.4/sc).toFixed(2)}" fill="#5b6b86" pointer-events="none">${ZN(i,j)}</text>`;
  if(!box)body+=`<rect class="zhit" x="${bx}" y="${by}" width="${bw}" height="${bh}" onclick="zoomTo('${FLOWK}',${i},${j})"><title>Zone ${ZN(i,j)} · ${LANE_N[j]} · ${THIRD_N[i]}: click to zoom</title></rect>`}
 body+=GRIDL;
 const vb=box?box.map(v=>v.toFixed(2)).join(' '):'0 0 68 105';
 const z=R.share, lz=LR.share, M=t.maps;
 let info='';if(box){const [i,j]=zm,v=R.pm[i][j],dom=v.indexOf(Math.max(...v)),n=v.reduce((a,b)=>a+b,0),ln=LR.pm[i][j].reduce((a,b)=>a+b,0);
  info=`<div class="zinfo"><b>Zone ${ZN(i,j)} · ${LANE_N[j]} · ${THIRD_N[i]}</b><br>${n.toFixed(1)} ${FLOWK} per match (league ${ln.toFixed(1)}) · ${z[i][j].toFixed(1)}% of the team's ${FLOWK} (league ${lz[i][j].toFixed(1)}%)<br>
   ${FLOWK==='passes'?`${R.ok[i][j].toFixed(0)}% completed (league ${LR.ok[i][j].toFixed(0)}%) · `:''}${R.fwd[i][j].toFixed(0)}% forward (league ${LR.fwd[i][j].toFixed(0)}%) · average ${R.len[i][j].toFixed(0)} m · mostly ${DIRN[dom]}
   <br><a href="#" onclick="zoomTo('${FLOWK}');return false">← back to the full pitch</a></div>`}
 return `<div class="map" id="map-${FLOWK}"><h4>${FLOWK==='passes'?'Passes':'Carries'}${box?' <span class="zb">zoomed</span>':''}</h4>
  <div class="pbox" style="aspect-ratio:68/105"><svg viewBox="${vb}" preserveAspectRatio="xMidYMid meet" style="${box?`aspect-ratio:${box[2].toFixed(2)}/${box[3].toFixed(2)};width:${Math.min(100,100*105/68*box[2]/box[3]).toFixed(1)}%`:''}" ${box?`onclick="zoomTo('${FLOWK}')" class="zoomed"`:''}>${body}${LINES}</svg></div>
  ${box?info:totals(z,lz)}<div class="cap">${M.cap[FLOWK]}<br><span class="sub2">${FLOWK==='passes'?'Open-play passes, completed or not':'Carries of 5 m or more'} · wedge = direction, length ~ volume per match · dark = most common direction${mapMode==='diff'?' · dashed orange = league average':''}</span></div></div>`}
function panel(t,k,title,sub,zoned,hf){if(zoned===2)return flowPanel(t,k);const M=t.maps,half=!zoned||hf==='half',H=half?52.5:105,zm=zoned&&ZOOM[k],box=zm?zoneBox(zm[0],zm[1]):null,s=box?Math.min(68/box[2],105/box[3]):1;
 let body=M.grids[k]?heatFor(t,k,box):'';
 if(mapMode==='team'){
  if(k==='crosses')body+=M.crosses.map(([a,b,x,y,c])=>ln(a,b,x,y,c?'#08306b':'#9ecae1',c?1.1:.7,c?.85:.6)).join('');
  if(k==='shots')body=dots(M.shots,'#08519c',s); if(k==='conceded')body=dots(M.conceded,'#08519c',s);
  if(k==='corners')body+=M.corners.map(([a,b,x,y])=>ln(a,b,x,y,'#2166ac',.5,.35)).join('');
  if(k==='spshots')body=M.spshots.map(([a,b,g,z,kd])=>`<circle cx="${SX(b)}" cy="${SY(a)}" r="${(.6+Math.sqrt(g)*4.2).toFixed(2)}" fill="${z?SPCOL[kd]:'none'}" stroke="${SPCOL[kd]}" stroke-width=".4" opacity=".9"/>`).join('');
  if(k==='goalkicks')body+=M.goalkicks.map(([a,b,x,y,sh,ok])=>sh?`<circle cx="${SX(y)}" cy="${SY(x)}" r="${(1/s).toFixed(2)}" fill="${ok?'#08306b':'#9ecae1'}"/>`:ln(a,b,x,y,ok?'#08306b':'#9ecae1',ok?1:.7,ok?.8:.6)).join('');}
 if(k==='freekicks'){body=M.fks.map(([a,b,x,y,bx])=>bx?ln(a,b,x,y,'#2166ac',1,.8)+`<circle cx="${SX(b)}" cy="${SY(a)}" r=".7" fill="#2166ac"/>`
   :`<circle cx="${SX(b)}" cy="${SY(a)}" r=".6" fill="#9aa3ad" opacity=".7"/>`).join('')+
   M.fk_direct.map(([a,b,g,z])=>`<text x="${SX(b)}" y="${SY(a)+1.3}" text-anchor="middle" font-size="${z?5.5:4.2}" fill="${z?'#c8102e':'#08306b'}">★</text>`).join('')}
 if(k==='defence'&&M.def_med!=null)body+=blockBand(M.def_med,s);
 if(zoned&&!box)body+=zoneLayer(k,M.zones[k],DATA.league_zones[k],half);
 const vb=box?box.map(v=>v.toFixed(2)).join(' '):(zoned&&half?'0 0 68 52.5':half?'0 0 68 54':'0 0 68 105');
 const extra=k==='goalkicks'&&!box?`<div class="tot"><span>Short to</span> ${M.gk_rec.map(([p,n])=>`${p} <b>${n}</b>`).join(' · ')}</div>`:'';
 return `<div class="map" id="map-${k}"><h4>${title}${box?' <span class="zb">zoomed</span>':''}</h4>
  <div class="pbox" style="${zoned?`aspect-ratio:68/${H}`:''}"><svg viewBox="${vb}" preserveAspectRatio="xMidYMid meet" style="${box?`aspect-ratio:${box[2].toFixed(2)}/${box[3].toFixed(2)};width:${Math.min(100,100*H/68*box[2]/box[3]).toFixed(1)}%`:`aspect-ratio:${zoned&&half?'68/52.5':half?'68/54':'68/105'}`}" ${box?`onclick="zoomTo('${k}')" class="zoomed"`:''}>${body}${LINES}</svg></div>
  ${box?zoneInfo(t,k,zm[0],zm[1]).replace('back to the full pitch',half?'back to the half pitch':'back to the full pitch'):(zoned?totals(M.zones[k],DATA.league_zones[k],half):'')}${extra}<div class="cap">${M.cap[k]}<br><span class="sub2">${sub}</span></div></div>`}
function animVB(svg,from,to,ms=380){const t0=performance.now();const step=now=>{const p=Math.min(1,(now-t0)/ms),e=p<.5?2*p*p:1-Math.pow(-2*p+2,2)/2;
  svg.setAttribute('viewBox',from.map((v,i)=>v+(to[i]-v)*e).join(' '));if(p<1)requestAnimationFrame(step)};requestAnimationFrame(step)}
// block height: a band centred on the median x of all defensive actions, +/- 10 m (10 / 105 of the pitch length)
function blockBand(med,s=1){const h=10/105*100,y0=SY(Math.min(100,med+h)),y1=SY(Math.max(0,med-h)),ym=SY(med),m=(med*1.05).toFixed(0);
 return `<g pointer-events="none"><rect x=".5" y="${y0.toFixed(2)}" width="67" height="${(y1-y0).toFixed(2)}" fill="rgba(225,29,72,.07)" stroke="#e11d48" stroke-width="2.4" vector-effect="non-scaling-stroke"/>
  <line x1=".5" x2="67.5" y1="${ym.toFixed(2)}" y2="${ym.toFixed(2)}" stroke="#e11d48" stroke-width="1.4" stroke-dasharray="4 3" vector-effect="non-scaling-stroke"/>
  <text x="${(67-1/s).toFixed(2)}" y="${(y1-1.2/s).toFixed(2)}" text-anchor="end" font-size="${(2.6/s).toFixed(2)}" font-weight="700" fill="#be123c" stroke="#fff" stroke-width="${(.8/s).toFixed(2)}" paint-order="stroke">median ${m} m ± 10 m</text></g>`}
