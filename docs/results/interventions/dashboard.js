/* Validated static summaries; no observed-market data or external services. */
'use strict';
const $ = id => document.getElementById(id);
const state = {family:'pooled', n:0, rule:'peer', reference:'external', focus:'spread', response:'gain', bounds:false, lever:'support', reserve:100, tab:'overview',peerPolicy:'spread'};
const palette = ['#08776f','#b65c28','#316a9b','#855b91','#807520','#b54d69','#406a4b','#635ec0','#4d8189','#8c623a'];
const lineCases = ['external','baseline','spread','cash-tenfold-highest','cash-tenfold-random','cash-tenfold-lowest','support-50','support-100','credit-500','credit-1000','cash-unlimited-highest','cash-unlimited-random','cash-unlimited-lowest','aggregator-1','aggregator-4','aggregator-full','subsidy-50','subsidy-100','access100-external','access100-sharing'];
const selected = new Set(['external','baseline','spread','cash-tenfold-highest','support-100','credit-1000']);
const burdenLabels = {subsidy:'Company-paid commissions / kiosk',density:'Network density', cash_grant:'Company cash grants / kiosk',float_grant:'Company float grants / kiosk',initial_cash:'Extra initial cash / kiosk',credit_debt:'Outstanding float debt / kiosk',staff:'Supported kiosk count',client_pct:'Aggregator coverage (%)'};
let meta, summaries, lookup, graphRows = [], graphRequest = 0;
const chunkCache = new Map();
const fmt = (value, digits=1) => Number(value).toLocaleString('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits});
const signed = value => `${value > 0 ? '+' : ''}${fmt(value,2)}`;
const esc = text => String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const color = name => palette[Math.max(0,lineCases.indexOf(name)) % palette.length];
const guaranteed = name => ['cash-unlimited','aggregator'].includes(meta.cases[name]?.block.replace(/^off-/,''));
const visibleScenario = name => {name=name.replace(/^off-/,'');return !name.startsWith('aggregator-') || name==='aggregator-full' || [1,2,4,8,16,24].includes(Number(name.split('-')[1]));};
const gainKey = () => `gain_${state.reference}`;
const responseKey = () => state.response === 'service' ? 'service' : gainKey();
const responseLabel = () => state.response === 'service' ? 'Customer value served (%)' : 'Paired gain (percentage points)';
const key = (family,n,name,rule) => `${family}|${n}|${name}|${rule}`;
const cell = (name,n=state.n) => lookup.get(key(state.family,n,name,state.rule));
const decode = data => data.rows.map(row => Object.fromEntries(data.fields.map((field,i) => [field,row[i]])));
async function getJSON(path) {
  const result = await fetch(path);
  if (!result.ok) throw new Error(`Could not load ${path} (${result.status}).`);
  return result.json();
}

function description(name) {
  if(name.startsWith('off-'))return description(name.slice(4))+' Peer trading is disabled; outside-only rebalancing retains 50% access. Only Peer first was simulated; both routing views reuse those same runs.';
  const c = meta.cases[name], settings = c.settings;
  switch(c.block) {
    case 'access100': return `Every kiosk has outside-provider access. ${settings['sharing-mode']==='No sharing'?'Peer trading is disabled.':'Network sharing with external fallback is enabled.'} Travel/service delay, opening hours and exchange limits are unchanged. This is an access benchmark; ordinary intervention scenarios retain 50% access.`;
    case 'subsidy': return `The company pays ${settings['commission-subsidy-percent']}% of the ordinary 1% peer commission. Settlement payments add cash to the market. Sharing with external fallback remains enabled; other added interventions are off.`;
    case 'external': return 'Operators rebalance only with an outside provider; peer trading is disabled. Outside access is 50%, service is open 8 of every 12 ticks, travel plus service takes 3+1 ticks, and each exchange is capped at 500. No added intervention or subsidy.';
    case 'baseline': return 'Network sharing with external fallback, ordinary commissions, and no added company intervention. The trading-rule control determines how feasible sources are chosen.';
    case 'cash-tenfold': return 'One existing operator starts with 5,000 cash and 5,000 float. Its original ties, location and customer profile are retained. Total extra capital matches the spread control.';
    case 'cash-unlimited': return 'One existing operator receives continuing company-funded cash/float top-ups. Original ties and booking limits still constrain sharing. This is an unlimited-funding upper bound.';
    case 'spread': return 'The same extra 4,500 cash and 4,500 float as a finite cash hub is divided equally among all original kiosks. No operator is designated as a hub.';
    case 'aggregator': return `A guaranteed subset (${name === 'aggregator-full' ? 'every kiosk' : settings['aggregator-coverage-count']+' kiosks'}) receives instantaneous company top-ups and takes no refill trips. This assumes enough continuing funding and service capacity.`;
    case 'support': return `${settings['service-support-percent']}% of kiosks, rounded to whole operators, stay open while rebalancing. Settlement delays, reservations and initial balances are unchanged.`;
    case 'credit': return `Each ordinary kiosk can draw up to ${fmt(settings['float-credit-limit'],0)} in interest-free revolving float credit. Surplus float repays the loan. Outstanding debt is not a grant.`;
    default: return `Trigger ${settings['low-balance-percent']}%, target ${settings['target-balance-percent']}%, minimum reserve ${settings['minimum-reserve']}. These three controls vary jointly; other added interventions are off.`;
  }
}

function updateURL() {
  const query = new URLSearchParams({family:state.family,size:state.n,rule:state.rule,reference:state.reference,focus:state.focus,tab:state.tab,response:state.response,lever:state.lever,reserve:state.reserve,bounds:state.bounds?'1':'0',peerPolicy:state.peerPolicy});
  if(state.tab==='compare'){query.set('comparators',pairPolicies.join(','));query.set('gap',String(pairGap));}
  history.replaceState(null,'',`${location.pathname}?${query}`);
}

function populateFocus() {
  const groups = new Map();
  for (const [name,c] of Object.entries(meta.cases)) {
    if (!cell(name) || !visibleScenario(name)) continue;
    if (!groups.has(c.block)) groups.set(c.block,[]);
    groups.get(c.block).push([name,c.label]);
  }
  const titles = {access100:'Universal outside-access benchmarks',subsidy:'Commission subsidies',external:'External-only control',baseline:'Sharing without added support',spread:'Matched capital control','cash-tenfold':'Finite cash hubs','cash-unlimited':'Unlimited cash hubs',aggregator:'Aggregator guarantees',support:'Shop-open support',credit:'Float credit',refill:'Refill settings'};
  $('focus').innerHTML = [...groups].map(([group,options]) => `<optgroup label="${esc(titles[group]??titles[group.replace(/^off-/,'')]+' · peers disabled')}">${options.map(([name,label]) => `<option value="${esc(name)}">${esc(label)}</option>`).join('')}</optgroup>`).join('');
  if (!cell(state.focus) || !visibleScenario(state.focus)) state.focus = 'spread';
  $('focus').value = state.focus;
}

function renderCards() {
  const r = cell(state.focus), block = meta.cases[state.focus].block.replace(/^off-/,'');
  const effect = r[gainKey()], harm = r[`${state.reference}_harm`];
  let effort = [r.graphs,'Eligible synthetic graphs','20 matched seeds per graph'];
  if (['spread','cash-tenfold'].includes(block)) effort = [r.initial_cash,'Extra initial cash / kiosk',`Plus ${fmt(r.initial_float,0)} extra float / kiosk`];
  if (guaranteed(state.focus)) effort = [r.cash_grant,'Company cash grants / kiosk',`Plus ${fmt(r.float_grant,0)} float grants / kiosk`];
  if (block === 'support') effort = [r.staff_pct,'Actual shop-open coverage (%)',`${fmt(r.staff,1)} supported kiosks on average`];
  if (block === 'subsidy') effort = [r.subsidy,'Company-paid commissions / kiosk',`${meta.cases[state.focus].settings['commission-subsidy-percent']}% of the ordinary 1% fee`];
  if (block === 'credit') effort = [r.credit_debt,'Outstanding float debt / kiosk',`Line capacity ${fmt(r.credit_line,0)} / kiosk`];
  const cards = [
    [`${fmt(r.service,2)}%`,'Customer value served',`${fmt(r.transaction_service,1)}% of transaction requests`],
    [`${signed(effect)} pp`,'Paired change in value served',`10–90% graph range: ${signed(r[`${state.reference}_q10`])} to ${signed(r[`${state.reference}_q90`])}`],
    [`${fmt(harm,1)}%`,'Graphs harmed',`Mean loss greater than 0.1 pp · ${r.graphs} graphs`],
    [fmt(effort[0],1),effort[1],effort[2]]
  ];
  $('cards').innerHTML = cards.map(([number,label,sub]) => `<article><span class="number">${number}</span><span class="label">${esc(label)}</span><span class="sub">${esc(sub)}</span></article>`).join('');
  $('focus-description').textContent = description(state.focus);
  const population = state.n ? `20 graphs of ${state.n} kiosks` : '460 graphs, equally weighted across sizes 2–24';
  $('selection-note').textContent = `${state.family === 'pooled' ? 'Pooled primary generator' : 'Corrected hub sensitivity generator'} · ${population} · Gains compare matched graph/seed runs. The focus case has ${r.graphs} eligible graphs. Reference: ${$('reference').selectedOptions[0].textContent}. ${state.reference==='universal'?'This benchmark also changes outside access for policies using 50% access. ':''}“pp” means percentage points.`;
}

function frame(id,xDomain,yDomain,xLabel,yLabel,xTicks) {
  const width = Math.max(300,Math.floor($(id).getBoundingClientRect().width));
  const height = width < 500 ? 300 : 365;
  const m = {l:60,r:22,t:22,b:53}, w = width-m.l-m.r, h = height-m.t-m.b;
  const expand = d => d[0] === d[1] ? [d[0]-1,d[1]+1] : d;
  xDomain = expand(xDomain); yDomain = expand(yDomain);
  const x = value => m.l + (value-xDomain[0])/(xDomain[1]-xDomain[0])*w;
  const y = value => m.t + h - (value-yDomain[0])/(yDomain[1]-yDomain[0])*h;
  let content = '';
  for (let i=0;i<=4;i++) {
    const value = yDomain[0]+(yDomain[1]-yDomain[0])*i/4, sy=y(value);
    content += `<line class="grid" x1="${m.l}" x2="${width-m.r}" y1="${sy}" y2="${sy}"/><text text-anchor="end" x="${m.l-10}" y="${sy+4}">${esc(fmt(value,Math.abs(value)<10?1:0))}</text>`;
  }
  const ticks = xTicks || Array.from({length:5},(_,i)=>xDomain[0]+(xDomain[1]-xDomain[0])*i/4);
  for (const value of ticks) content += `<text text-anchor="middle" x="${x(value)}" y="${height-m.b+22}">${esc(fmt(value,Math.abs(value)<1 && value!==0?2:0))}</text>`;
  content += `<text class="axis-label" text-anchor="middle" x="${m.l+w/2}" y="${height-7}">${esc(xLabel)}</text><text class="axis-label" text-anchor="middle" transform="translate(15 ${m.t+h/2}) rotate(-90)">${esc(yLabel)}</text>`;
  return {width,height,m,x,y,content,wrap:body=>`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(yLabel+' by '+xLabel)}">${content}${body}</svg>`};
}

function lineChart(id,series,xLabel,yLabel,{xTicks,absolute=false}={}) {
  const points = series.flatMap(s=>s.points).filter(p=>Number.isFinite(p.y));
  if (!points.length) {$(id).innerHTML='<p class="empty-chart">Select a policy to draw its response curve.</p>';return;}
  const xs=points.map(p=>p.x), ys=points.map(p=>p.y);
  let lo=Math.min(0,...ys), hi=Math.max(0,...ys);
  const pad=Math.max(.5,(hi-lo)*.12);lo-=lo<0?pad:0;hi+=pad;
  if(absolute){lo=0;hi=100;}
  const f=frame(id,[Math.min(...xs),Math.max(...xs)],[lo,hi],xLabel,yLabel,xTicks);
  let body=lo<=0 && hi>=0 ? `<line class="zero" x1="${f.m.l}" x2="${f.width-f.m.r}" y1="${f.y(0)}" y2="${f.y(0)}"/>` : '';
  for(const s of series){
    const p=s.points.slice().sort((a,b)=>a.x-b.x);
    if(!p.length)continue;
    body+=`<path d="${p.map((p,i)=>`${i?'L':'M'}${f.x(p.x)},${f.y(p.y)}`).join(' ')}" fill="none" stroke="${s.color}" stroke-width="${s.strong?3.5:2}" opacity="${s.strong?1:.83}"/>`;
    body+=p.map(p=>`<circle class="dot" cx="${f.x(p.x)}" cy="${f.y(p.y)}" r="${s.strong?4.4:3}" fill="${s.color}"><title>${esc(s.label)} · ${esc(p.title || `${p.x}: ${fmt(p.y,2)}`)}</title></circle>`).join('');
  }
  $(id).innerHTML=f.wrap(body);
}

function renderOverview() {
  const choices=[...new Set([...lineCases,state.focus])].filter(name=>meta.cases[name] && (state.bounds || !guaranteed(name)));
  $('line-options').innerHTML=choices.map(name=>`<label><input type="checkbox" value="${esc(name)}" ${selected.has(name)?'checked':''}><span class="swatch" style="background:${color(name)}"></span>${esc(meta.cases[name].label)}</label>`).join('');
  $('line-options').querySelectorAll('input').forEach(input=>input.addEventListener('change',()=>{input.checked?selected.add(input.value):selected.delete(input.value);renderOverview();}));
  const names=choices.filter(name=>selected.has(name));
  const sizes=state.n?[state.n]:Array.from({length:23},(_,i)=>i+2);
  const series=names.map(name=>({label:meta.cases[name].label,color:color(name),strong:name===state.focus,
    points:sizes.map(n=>({n,r:cell(name,n)})).filter(p=>p.r).map(({n,r})=>({x:n,y:r[responseKey()],title:`${n} kiosks · ${fmt(r[responseKey()],2)}${state.response==='service'?'%':' pp'} · ${r.graphs} graphs`}))}));
  lineChart('size-chart',series,'Kiosks in market',responseLabel(),{absolute:state.response==='service',xTicks:state.n?[state.n]:[2,6,10,14,18,22,24]});
  $('size-note').textContent=state.n?'One size is selected; each marker is the mean across 20 graphs. Select all sizes to see response curves.':'Each marker averages 20 graph means. Numeric axes preserve market size; lines are guides between tested integer sizes.';
  const records=summaries.filter(r=>meta.cases[r.scenario] && r.family===state.family && r.n===state.n && r.rule===state.rule && visibleScenario(r.scenario) && !['refill','off-refill'].includes(meta.cases[r.scenario].block) && (state.bounds || !guaranteed(r.scenario))).sort((a,b)=>b[gainKey()]-a[gainKey()]);
  $('policy-table').innerHTML='<thead><tr><th>Intervention</th><th>Graphs</th><th>Value served</th><th>Paired gain</th><th>Graphs harmed</th><th>Extra initial cash / kiosk</th><th>Extra initial float / kiosk</th><th>Cash grants / kiosk</th><th>Float grants / kiosk</th><th>Float debt / kiosk</th><th>Company-paid commissions / kiosk</th><th>Actual shop-open coverage</th></tr></thead><tbody>'+records.map(r=>`<tr class="${r.scenario===state.focus?'focused-row':''}"><td><button data-case="${esc(r.scenario)}">${esc(meta.cases[r.scenario].label)}</button></td><td>${r.graphs}</td><td>${fmt(r.service,2)}%</td><td class="${r[gainKey()]<0?'negative':'positive'}">${signed(r[gainKey()])} pp</td><td>${fmt(r[`${state.reference}_harm`])}%</td><td>${fmt(r.initial_cash,0)}</td><td>${fmt(r.initial_float,0)}</td><td>${fmt(r.cash_grant,0)}</td><td>${fmt(r.float_grant,0)}</td><td>${fmt(r.credit_debt,0)}</td><td>${fmt(r.subsidy??0,0)}</td><td>${fmt(r.staff_pct)}%</td></tr>`).join('')+'</tbody>';
  $('policy-table').querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>focusCase(button.dataset.case)));
  $('download-summary').onclick=()=>downloadCSV(records,`interventions-${state.family}-${state.n||'all'}-${state.rule}.csv`);
}

function renderCoverage() {
  const lever=$('lever').value;
  const sizes=state.n?[state.n]:[4,8,12,16,20,24];
  const xs=lever==='support'?[0,25,50,75,100]:lever==='credit'?[0,250,500,1000]:lever==='subsidy'?[0,50,100]:[0,1,2,4,8,16,24];
  const labels={subsidy:'Company share of peer commission (%)',support:'Requested shop-open coverage (%)',credit:'Float line capacity per kiosk',aggregator:'Kiosks served by aggregator'};
  const series=sizes.map((n,i)=>{
    const tested=lever==='aggregator'?[...new Set([...xs.filter(x=>x<=n),n])].sort((a,b)=>a-b):xs;
    return {label:`${n} kiosks`,color:palette[i],strong:!!state.n,points:tested.map(x=>({x,r:cell(x===0?'baseline':`${lever==='support'?'support':lever}-${x}`,n)})).filter(p=>p.r).map(({x,r})=>({x,y:r[responseKey()],title:`${n} kiosks · setting ${x} · ${fmt(r[responseKey()],2)}${state.response==='service'?'%':' pp'} · ${r.graphs} graphs`}))};
  });
  $('coverage-description').textContent=lever==='subsidy'?'Each curve varies the company-paid share of the ordinary 1% peer commission. Company payments add cash as well as reducing requester-paid fees. No other added intervention is enabled.':lever==='aggregator'?'Each curve keeps market size fixed as the number of guaranteed clients increases. The endpoint at full coverage is an ideal guarantee, with continuing company cash and float funding.':lever==='credit'?'Each curve varies the revolving float-credit cap while keeping market size fixed. Initial cash is unchanged; unused capacity is not a grant.':'Each curve varies the share of kiosks that remain open while rebalancing. Requested percentages round to whole kiosks, so small markets can have repeated actual coverage.';
  lineChart('coverage-chart',series,labels[lever],responseLabel(),{absolute:state.response==='service',xTicks:xs.filter(x=>lever!=='aggregator'||x<=Math.max(...sizes))});
  $('coverage-legend').innerHTML=series.map(s=>`<span><i class="swatch" style="background:${s.color}"></i>${esc(s.label)}</span>`).join('');
  $('coverage-note').textContent=`${state.n?'Selected market size':'Representative sizes shown separately; select a specific size above for any size from 2–24'}. The zero setting retains network sharing plus external fallback. Its gain against external-only includes the effect of sharing. Each curve keeps its comparison graphs fixed.`;
}

function refillName(trigger,target,reserve) {return trigger===25 && target===50 && reserve===100?'baseline':`refill-${trigger}-${target}-${reserve}`;}
function renderRefill() {
  const reserve=Number($('reserve').value),triggers=[15,25,35],targets=[40,50,60];
  const all=triggers.flatMap(t=>targets.map(g=>cell(refillName(t,g,reserve))));
  const max=Math.max(1,...all.map(r=>Math.abs(r[gainKey()])));
  const heat=r=>{const value=r[gainKey()],alpha=.1+.55*Math.abs(value)/max;return value>=0?`rgba(8,119,111,${alpha})`:`rgba(182,92,40,${alpha})`;};
  $('refill-map').innerHTML='<table class="heatmap"><caption>Columns: target balance · Rows: refill trigger</caption><thead><tr><th>Trigger ↓<br>Target →</th>'+targets.map(t=>`<th>${t}%</th>`).join('')+'</tr></thead><tbody>'+triggers.map(t=>`<tr><th>${t}%</th>`+targets.map(g=>{const name=refillName(t,g,reserve),r=cell(name);return `<td><button data-case="${name}" class="${name==='baseline'?'reference-cell':''}" style="background:${heat(r)}" aria-label="Trigger ${t}%, target ${g}%, reserve ${reserve}: ${signed(r[gainKey()])} percentage points"><span>${signed(r[gainKey()])}</span><small>percentage points</small></button></td>`;}).join('')+'</tr>').join('')+'</tbody></table>';
  const focus=meta.cases[state.focus].block==='refill' && meta.cases[state.focus].settings['minimum-reserve']===reserve?state.focus:refillName(25,50,reserve);
  const r=cell(focus);
  $('refill-detail').innerHTML=`<p class="eyebrow">SELECTED SETTING</p><h3>${esc(meta.cases[focus].label)}</h3><dl><dt>Value served</dt><dd>${fmt(r.service,2)}%</dd><dt>Paired gain</dt><dd>${signed(r[gainKey()])} pp</dd><dt>Graphs harmed</dt><dd>${fmt(r[`${state.reference}_harm`])}%</dd><dt>Closed kiosk-time</dt><dd>${fmt(r.closed)}%</dd><dt>Eligible graphs</dt><dd>${r.graphs}</dd></dl><p class="chart-note">${esc(description(focus))}</p>`;
  $('refill-map').querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>focusCase(button.dataset.case)));
}

async function renderNetworks() {
  const request=++graphRequest,family=state.family,block=meta.cases[state.focus].block;
  $('network-loading').textContent='Loading graph-level results…';
  $('download-graphs').disabled=true;
  graphRows=[];
  try {
    const cacheKey=`${family}-${block}`;
    if(!chunkCache.has(cacheKey))chunkCache.set(cacheKey,getJSON(`data/graphs-${cacheKey}.json`).then(decode).catch(error=>{chunkCache.delete(cacheKey);throw error;}));
    const rows=await chunkCache.get(cacheKey);
    if(request!==graphRequest || state.tab!=='networks')return;
    graphRows=rows.filter(r=>r.scenario===state.focus && r.rule===state.rule && (!state.n || meta.networks[r.graph].n_nodes===state.n));
    $('network-loading').textContent='';
    $('download-graphs').disabled=false;
    $('network-note').textContent=`${meta.cases[state.focus].label} · ${graphRows.length} graph means · 20 matched seeds each. Harm means a graph-average loss greater than 0.1 percentage points. The 10–90% range describes variation across graphs, not estimation uncertainty.`;
    drawDistribution();drawBurden();
  } catch(error){$('network-loading').textContent=error.message;}
}

function drawDistribution() {
  const values=graphRows.map(r=>r[gainKey()]).sort((a,b)=>a-b);
  if(!values.length)return;
  let lo=Math.min(0,...values),hi=Math.max(0,...values),pad=Math.max(.2,(hi-lo)*.08);
  const f=frame('distribution-chart',[lo-pad,hi+pad],[0,100],'Paired gain (percentage points)','Cumulative share of graphs (%)');
  let path=`M${f.x(lo-pad)},${f.y(0)}`;
  values.forEach((value,i)=>{path+=` H${f.x(value)} V${f.y(100*(i+1)/values.length)}`;});
  path+=` H${f.x(hi+pad)}`;
  const body=`<line class="zero" x1="${f.x(0)}" x2="${f.x(0)}" y1="${f.m.t}" y2="${f.height-f.m.b}"/><path d="${path}" stroke="#08776f" stroke-width="2.5" fill="none"/>`;
  $('distribution-chart').innerHTML=f.wrap(body);
}

function drawBurden() {
  const burden=$('burden').value;
  const points=graphRows.map(r=>({r,x:burden==='density'?meta.networks[r.graph].density:r[burden],y:r[gainKey()]}));
  if(!points.length)return;
  const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
  let xlo=Math.min(...xs),xhi=Math.max(...xs),ylo=Math.min(0,...ys),yhi=Math.max(0,...ys);
  const ypad=Math.max(.3,(yhi-ylo)*.08);ylo-=ypad;yhi+=ypad;
  const f=frame('burden-chart',[xlo,xhi],[ylo,yhi],burdenLabels[burden],'Paired gain (percentage points)');
  let body=`<line class="zero" x1="${f.m.l}" x2="${f.width-f.m.r}" y1="${f.y(0)}" y2="${f.y(0)}"/>`;
  body+=points.map(p=>`<circle class="dot" cx="${f.x(p.x)}" cy="${f.y(p.y)}" r="3.7" fill="#08776f" fill-opacity=".48"><title>${esc(p.r.graph)} · ${meta.networks[p.r.graph].n_nodes} kiosks · ${esc(burdenLabels[burden])}: ${fmt(p.x,2)} · gain ${signed(p.y)} pp</title></circle>`).join('');
  $('burden-chart').innerHTML=f.wrap(body);
}

function renderSettings() {
  const comparing=['compare','peers'].includes(state.tab);
  const policies=state.tab==='peers'?[state.peerPolicy,'off-'+state.peerPolicy,'baseline','external']:pairPolicies;
  const selectedCase=comparing?{settings:{}}:meta.cases[state.focus],active={...meta.base,...selectedCase.settings,'trading-rule':state.focus.startsWith('off-')&&!comparing?'Peer first':state.rule==='peer'?'Peer first':'Fastest full refill'};
  $('settings-note').textContent=comparing?'Common controls and comparator-specific changes are shown below. Letters refer to the compared policies above. Every contrast uses the same eligible networks and paired customer requests.':'Changes for the focus intervention are highlighted below. Operators face the same requested transactions, network ties and kiosk locations in every matched comparison.';
  const excluded=new Set(['number-of-kiosks','network-density','selected-market','show-balances?','requests-per-tick']);
  const display=value=>typeof value==='boolean'?(value?'Yes':'No'):String(value);
  const extra=[['Market size',state.n?`${state.n} kiosks`:'2–24 kiosks','Imported network size'],['Customer requests / tick',state.n?`${2*state.n}`:'2 × kiosk count','2 × kiosk count'],['Run length','1,000 ticks','1,000 ticks'],['Random repetitions','20 matched seeds / graph','20 matched seeds / graph']];
  const rows=extra.map(([name,current,reference])=>`<tr><td>${esc(name)}</td><td>${esc(current)}</td><td>${esc(reference)}</td></tr>`);
  for(const [name,value] of Object.entries(active)){
    if(excluded.has(name))continue;
    const referenceSettings=state.reference==='universal'?(meta.cases['access100-external']?.settings??{}):state.reference==='external'?(meta.cases.external?.settings??{}):{};
    const baseValue=name==='trading-rule'?(state.reference==='peer'?'Peer first':(state.rule==='peer'?'Peer first':'Fastest full refill')):(referenceSettings[name]??meta.base[name]);
    const variants=comparing?policies.map(policy=>meta.cases[policy].settings[name]??value):[value];
    const current=new Set(variants.map(display)).size===1?display(variants[0]):variants.map((v,i)=>`${String.fromCharCode(65+i)}: ${display(v)}`).join(' · ');
    const changed=variants.some(v=>display(v)!==display(baseValue));
    rows.push(`<tr class="${changed?'changed':''}"><td>${esc(name.replaceAll('-',' '))}</td><td>${esc(current)}</td><td>${esc(display(baseValue))}</td></tr>`);
  }
  $('settings-table').innerHTML=`<thead><tr><th>Parameter</th><th>${comparing?'Compared policies':'Focus intervention'}</th><th>Selected gain reference</th></tr></thead><tbody>`+rows.join('')+'</tbody>';
}

function focusCase(name) {
  state.focus=name;
  if(meta.cases[name].block==='refill'){
    state.reserve=meta.cases[name].settings['minimum-reserve'];$('reserve').value=String(state.reserve);
  }
  if(guaranteed(name)){state.bounds=true;$('bounds').checked=true;}
  selected.add(name);
  render();
}

function render() {
  $('response').value=state.response;$('coverage-response').value=state.response;
  populateFocus();renderCards();renderSettings();
  document.querySelector('.focus-row').hidden=['compare','peers'].includes(state.tab);$('cards').hidden=['compare','peers'].includes(state.tab);$('reference').disabled=['compare','peers'].includes(state.tab);
  document.querySelectorAll('[role=tabpanel]').forEach(panel=>{panel.hidden=panel.id!==state.tab;});
  document.querySelectorAll('[role=tab]').forEach(tab=>{const active=tab.dataset.tab===state.tab;tab.setAttribute('aria-selected',active);tab.tabIndex=active?0:-1;});
  if(state.tab==='overview')renderOverview();
  if(state.tab==='compare'){
    $('selection-note').textContent='The selected generator, size and routing apply to every compared policy. The common gain baseline cancels from each pairwise difference.';
    renderComparisons();
  }
  if(state.tab==='coverage')renderCoverage();
  if(state.tab==='refill')renderRefill();
  if(state.tab==='networks')renderNetworks();
  if(state.tab==='peers')renderPeers();
  updateURL();
}

function downloadCSV(rows,filename) {
  if(!rows.length)return;
  const fields=Object.keys(rows[0]);
  const quote=value=>`"${String(value??'').replaceAll('"','""')}"`;
  const data=[fields,...rows.map(r=>fields.map(field=>r[field]))].map(row=>row.map(quote).join(',')).join('\r\n');
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([data],{type:'text/csv;charset=utf-8'}));link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

async function init() {
  try {
    const [metadata,table]=await Promise.all([getJSON('data/metadata.json'),getJSON('data/summaries.json')]);
    meta=metadata;summaries=decode(table);lookup=new Map(summaries.map(r=>[key(r.family,r.n,r.scenario,r.rule),r]));
    for(let n=2;n<=24;n++)$('size').add(new Option(`${n} kiosks`,String(n)));
    if(!meta.cases.external){
      state.reference='rule';$('reference').value='rule';
      $('reference').querySelector('[value="external"]').disabled=true;
      $('reference-status').textContent='Matched external-only controls are running. Existing results remain available against sharing plus external fallback; this page will enable external-only when the validated export is ready.';
      $('reference-status').hidden=false;
      const waiting=setInterval(async()=>{try{const latest=await getJSON(`data/metadata.json?check=${Date.now()}`);if(latest.cases.external){clearInterval(waiting);const readyURL=new URL(location.href);readyURL.searchParams.set('reference','external');location.replace(readyURL);}}catch{}},30000);
    }
    $('run-count').textContent=fmt(meta.runs,0);
    if(meta.subsidy_runs||meta.universal_access_runs)$('study-scope').textContent=`Gains default to matched external-only rebalancing. Sharing-based references remain selectable. The unified study contains ${fmt(meta.intervention_runs,0)} intervention runs, including ${fmt(meta.subsidy_runs,0)} subsidized cases and ${fmt(meta.peer_disabled_runs??0,0)} peer-disabled cases, plus ${fmt(meta.external_control_runs,0)} external-only controls.`;
    $('lever').querySelector('[value="subsidy"]').disabled=!meta.cases['subsidy-100'];
    $('reference').querySelector('[value="universal"]').disabled=!meta.cases['access100-external'];
    const query=new URLSearchParams(location.search);
    for(const [id,field] of [['family','family'],['size','n'],['rule','rule'],['reference','reference'],['response','response'],['lever','lever'],['reserve','reserve']]){
      const value=query.get(id);
      if(value!==null && [...$(id).options].some(o=>o.value===value&&!o.disabled)){$(id).value=value;state[field]=['n','reserve'].includes(field)?Number(value):value;}
    }
    if(meta.cases[query.get('focus')])state.focus=query.get('focus');
    if(['overview','compare','coverage','refill','networks','peers'].includes(query.get('tab'))&&(query.get('tab')!=='peers'||meta.peer_disabled_runs))state.tab=query.get('tab');
    if(meta.cases['off-'+query.get('peerPolicy')])state.peerPolicy=query.get('peerPolicy');
    const comparators=(query.get('comparators')||'').split(',');
    if(comparators.length>=2 && comparators.length<=6 && new Set(comparators).size===comparators.length && comparators.every(name=>meta.cases[name] && visibleScenario(name)))pairPolicies=comparators;
    if(query.has('gap') && Number.isFinite(Number(query.get('gap'))) && Number(query.get('gap'))>=0 && Number(query.get('gap'))<=100)pairGap=Number(query.get('gap'));
    state.bounds=query.get('bounds')==='1'||guaranteed(state.focus);$('bounds').checked=state.bounds;
    selected.add(state.focus);
    $('provenance').innerHTML=`<p><strong>${fmt(meta.runs,0)} validated runs</strong> · ${meta.graphs} synthetic graphs · ${meta.seeds.length} seeds · ${meta.ticks} ticks. Each generator has 20 graphs at each size from 2–24.</p><ul>${meta.validation.map(v=>`<li>${esc(v)}</li>`).join('')}</ul><p>Model SHA-256: <code>${esc(meta.model_sha256)}</code><br>Frozen source revision: <code>${esc(meta.source_revision)}</code></p><p>${esc(meta.aggregation)}</p>`;
    $('dashboard').hidden=false;$('load-status').hidden=true;
    for(const [id,field] of [['family','family'],['size','n'],['rule','rule'],['reference','reference'],['response','response'],['lever','lever'],['reserve','reserve']])$(id).addEventListener('change',()=>{state[field]=['n','reserve'].includes(field)?Number($(id).value):$(id).value;render();});
    $('focus').addEventListener('change',()=>focusCase($('focus').value));
    $('bounds').addEventListener('change',()=>{state.bounds=$('bounds').checked;if(!state.bounds && guaranteed(state.focus))state.focus='spread';render();});
    $('coverage-response').addEventListener('change',()=>{state.response=$('coverage-response').value;render();});
    $('burden').addEventListener('change',()=>{if(graphRows.length)drawBurden();});
    $('download-graphs').onclick=()=>downloadCSV(graphRows.map(r=>({...r,...meta.networks[r.graph]})),`graph-means-${state.family}-${state.focus}-${state.rule}.csv`);
    initComparisons();
    initPeers();
    const tabs=[...document.querySelectorAll('[role=tab]')].filter(tab=>!tab.hidden);
    tabs.forEach((tab,i)=>{
      tab.addEventListener('click',()=>{state.tab=tab.dataset.tab;render();});
      tab.addEventListener('keydown',event=>{let next;if(event.key==='ArrowRight')next=(i+1)%tabs.length;if(event.key==='ArrowLeft')next=(i+tabs.length-1)%tabs.length;if(event.key==='Home')next=0;if(event.key==='End')next=tabs.length-1;if(next!==undefined){event.preventDefault();tabs[next].click();tabs[next].focus();}});
    });
    let resize;window.addEventListener('resize',()=>{clearTimeout(resize);resize=setTimeout(render,150);});
    render();
  }catch(error){$('load-status').textContent=`The dashboard could not load: ${error.message} Serve this page over HTTP, or use the published project site.`;$('load-status').hidden=false;console.error(error);}
}
init();
