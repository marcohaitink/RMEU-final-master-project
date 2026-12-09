/* Model of Play · style words shared by the landing page and the club page (5 bands of 20 league percentiles). */
// style line: fixed prefixes, every dimension, 5 bands of 20 percentiles (very low ... very high)
const STYLE=[['Possession','Possession',['very direct','direct','balanced','possession-oriented','dominant']],
 ['Build-up patience','Build-up patience',['very direct','direct','mixed','patient','very patient']],
 ['Box access','Box access',['rare','below average','average','frequent','lives in the final third']],
 ['Central play','Central play',['very wide','wide','balanced','central','very central']],
 ['Left-side bias','Left-side bias',['strongly right','right-leaning','balanced','left-leaning','strongly left']],
 ['Chance creation','Chance creation',['very low','low','average','high','very high']],
 ['Ball winning','Ball winning',['rare','below average','average','frequent','high and often']],
 ['Press','Press',['deep block','low-mid block','mid block','high','very high']],
 ['Denial','Denial',['concedes a lot','below average','average','restrictive','very restrictive']]];
const HEAD={'Possession':['very direct','direct','','possession-oriented','possession-dominant'],'Build-up patience':['very direct build-up','direct build-up','','patient build-up','very patient build-up'],
 'Box access':['rarely reaches the box','limited box access','','frequent box access','lives in the final third'],'Central play':['very wide attacks','wide attacks','','central attacks','very central attacks'],
 'Left-side bias':['strongly right-sided','right-leaning','','left-leaning','strongly left-sided'],'Chance creation':['very low chance creation','low chance creation','','high chance creation','very high chance creation'],
 'Ball winning':['rarely wins the ball','wins the ball rarely','','wins the ball often','wins the ball high and often'],'Press':['defends in a deep block','defends low','','presses high','presses very high'],
 'Denial':['concedes a lot','concedes territory','','restricts opponents','very restrictive']};
const band=p=>p<20?0:p<40?1:p<60?2:p<80?3:4;
function oneLine(t){const c=Object.fromEntries(t.cards.map(c=>[c.dim,c.pct]));
 // headline = style only (Output and Denial are results and stay in the profile line)
 const top=Object.keys(HEAD).filter(d=>c[d]!=null&&!['Chance creation','Denial'].includes(d)).sort((a,b)=>Math.abs(c[b]-50)-Math.abs(c[a]-50)).slice(0,3);
 const s=top.map(d=>HEAD[d][band(c[d])]).filter(Boolean).join(', ');return s.charAt(0).toUpperCase()+s.slice(1)}
function styleProfile(t){const c=Object.fromEntries(t.cards.map(c=>[c.dim,c]));
 return STYLE.map(([d,pre,w])=>{const k=c[d];if(!k)return '';const b=band(k.pct);
  return `<span class="sp b${b}"><em>${pre}${k.provisional?'†':''}</em>${w[b]}</span>`}).join('')}
