/* Comparison families share one eligible graph cohort and one ordered seed vector. */
'use strict';
const comparisonPresets = {
  access:['external','baseline','access100-external','access100-sharing'],
  subsidies:['baseline','subsidy-50','subsidy-100'],
  finite:['cash-tenfold-highest','cash-tenfold-lowest','cash-tenfold-random'],
  extremes:['cash-tenfold-highest','cash-tenfold-lowest'],
  unlimited:['cash-unlimited-highest','cash-unlimited-lowest','cash-unlimited-random'],
  capital:['cash-tenfold-highest','cash-tenfold-lowest','cash-tenfold-random','spread']
};
let pairPolicies=comparisonPresets.finite.slice(),pairGap=.1,pairFocus=0,pairRequest=0,pairResult=null;
const pairSeedCache=new Map();
const policyLetter = name => String.fromCharCode(65+pairPolicies.indexOf(name));
const pairCode = pair => `${policyLetter(pair.a)} − ${policyLetter(pair.b)}`;
const pvalue = p => p===null?'Not estimable':p<.0001?'<0.0001':fmt(p,4);
const pairSigned = value => `${value>0?'+':''}${fmt(value,3)}`;

function initComparisons() {
  $('pair-preset').querySelector('[value="access"]').disabled=!meta.cases['access100-sharing'];
  $('pair-preset').querySelector('[value="subsidies"]').disabled=!meta.cases['subsidy-100'];
  $('pair-gap').value=String(pairGap);
  $('pair-preset').addEventListener('change',()=>{
    const preset=$('pair-preset').value;
    if(comparisonPresets[preset]){pairPolicies=comparisonPresets[preset].slice();pairFocus=0;render();}
  });
  $('pair-add').addEventListener('change',()=>{
    const name=$('pair-add').value;
    if(name && !pairPolicies.includes(name) && pairPolicies.length<6){pairPolicies.push(name);pairFocus=0;render();}
  });
  $('pair-gap').addEventListener('change',()=>{
    const value=Number($('pair-gap').value);
    pairGap=Number.isFinite(value)?Math.max(0,Math.min(100,value)):.1;
    $('pair-gap').value=String(pairGap);render();
  });
  $('pair-download').addEventListener('click',()=>{
    if(!pairResult)return;
    downloadCSV(pairResult.pairs.map(p=>({generator:state.family,market_size:state.n||'common eligible sizes',routing:state.rule,
      policy_a:p.a,policy_b:p.b,label_a:meta.cases[p.a].label,label_b:meta.cases[p.b].label,
      difference_pp:p.mean,ci95_low_pp:p.low,ci95_high_pp:p.high,
      p_unadjusted:p.p,p_holm:p.adjusted_p,detected_at_05:p.significant,
      seed_blocks:p.n,df:p.df,common_graphs:p.graph_count,comparison_count:pairResult.pairs.length,
      shared_ergm_draws:pairResult.fit_draws,seed_ids:meta.seeds.join(';'),model_sha256:meta.model_sha256,
      graphs_a_above_gap_pct:p.a_better,graphs_b_above_gap_pct:p.b_better,
      family:pairPolicies.join(';'),eligible_sizes:pairResult.sizes.join(';'),
      illustrative_gap_pp:pairGap,draw_mean_range:Math.min(...p.draw_means.map(d=>d.mean))+';'+Math.max(...p.draw_means.map(d=>d.mean)),
      scope:'Monte Carlo seed uncertainty conditional on fixed synthetic library; CI is pointwise'})),`paired-comparisons-${state.family}-${state.n||'all'}-${state.rule}.csv`);
  });
}

function renderComparisonControls() {
  const preset=Object.entries(comparisonPresets).find(([,names])=>names.join(',')===pairPolicies.join(','));
  $('pair-preset').value=preset?preset[0]:'custom';
  $('pair-add').disabled=pairPolicies.length>=6;
  $('pair-add').innerHTML='<option value="">Choose a comparator…</option>'+Object.entries(meta.cases)
    .filter(([name])=>visibleScenario(name) && !pairPolicies.includes(name) && cell(name))
    .map(([name,c])=>`<option value="${esc(name)}">${esc(c.label)}</option>`).join('');
  $('pair-members').innerHTML=pairPolicies.map((name,i)=>`<span><b>${String.fromCharCode(65+i)}</b> ${esc(meta.cases[name].label)} <button class="remove-comparator" data-remove="${esc(name)}" aria-label="Remove ${esc(meta.cases[name].label)}" ${pairPolicies.length<=2?'disabled':''}>×</button></span>`).join('');
  $('pair-members').querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>{
    pairPolicies=pairPolicies.filter(name=>name!==button.dataset.remove);pairFocus=0;render();
  }));
  $('pair-settings').innerHTML=pairPolicies.map((name,i)=>`<article><h3>${String.fromCharCode(65+i)} · ${esc(meta.cases[name].label)}</h3><p>${esc(description(name))}</p></article>`).join('');
}

async function renderComparisons() {
  renderComparisonControls();
  const request=++pairRequest;
  $('pair-loading').textContent='Loading matched seed summaries…';$('pair-download').disabled=true;
  pairResult=null;
  $('pair-cards').innerHTML='';$('pair-table').innerHTML='';$('pair-forest').innerHTML='';
  const family=state.family;
  try {
    const blocks=[...new Set(pairPolicies.map(name=>meta.cases[name].block))];
    const loaded=await Promise.all(blocks.map(async block=>{
      const key=`${family}-${block}`;
      if(!pairSeedCache.has(key))pairSeedCache.set(key,getJSON(`data/seeds-${key}.json`).then(data=>{
        if(data.seed_ids.join(',')!==meta.seeds.join(','))throw new Error('Seed ordering differs from study metadata.');
        return decode(data);
      }).catch(error=>{pairSeedCache.delete(key);throw error;}));
      if(!chunkCache.has(key))chunkCache.set(key,getJSON(`data/graphs-${key}.json`).then(decode).catch(error=>{chunkCache.delete(key);throw error;}));
      return Promise.all([pairSeedCache.get(key),chunkCache.get(key)]);
    }));
    if(request!==pairRequest || state.tab!=='compare')return;
    pairResult=PairwiseStats.compare(loaded.flatMap(d=>d[0]),loaded.flatMap(d=>d[1]),pairPolicies,state.n,state.rule,meta.networks,meta.seeds,pairGap);
    $('pair-loading').textContent='';$('pair-download').disabled=false;
    $('pair-cohort').textContent=`${pairResult.graphs} common graphs · ${pairResult.sizes.length} eligible market size${pairResult.sizes.length===1?'':'s'} · ${pairResult.seeds} independent simulation-seed blocks · ${pairResult.fit_draws} shared ERGM draws · ${pairResult.pairs.length} pair${pairResult.pairs.length===1?'':'s'} in this correction family. ${pairResult.pairs.length===1?'Single pair: adjusted p equals raw p and does not account for previously inspected comparisons. ':''}${pairPolicies.some(guaranteed)?'Includes continuing-funding guarantees; service gains are not equal-budget comparisons.':''}`;
    $('pair-table-title').textContent=`All ${pairResult.pairs.length} comparison${pairResult.pairs.length===1?'':'s'} in this family`;
    drawComparisons();
  }catch(error){
    if(request!==pairRequest || state.tab!=='compare')return;
    $('pair-loading').textContent=error.message;
    $('pair-cohort').textContent='No inference is shown without a complete common network cohort and matched seeds.';
  }
}

function comparisonVerdict(pair) {
  if(!pair.estimable)return 'Not estimable: no seed variation';
  if(!pair.significant)return 'No detected difference';
  return `${pair.mean>0?policyLetter(pair.a):policyLetter(pair.b)} higher · Holm p < 0.05`;
}

function drawComparisons() {
  if(!pairResult)return;
  pairFocus=Math.min(pairFocus,pairResult.pairs.length-1);
  const p=pairResult.pairs[pairFocus];
  const interval=p.estimable?`${pairSigned(p.low)} to ${pairSigned(p.high)}`:'Not estimable';
  const cards=[
    [`${pairSigned(p.mean)} pp`,`${pairCode(p)} · difference in gains`,`${meta.cases[p.a].label} minus ${meta.cases[p.b].label}`],
    [interval,'Unadjusted 95% confidence interval','Monte Carlo variation across 20 seed blocks'],
    [pvalue(p.adjusted_p),'Holm-adjusted p-value',comparisonVerdict(p)],
    [Math.abs(p.mean)<pairGap?'Below gap':'At / above gap',`Mean gap compared with ${fmt(pairGap,2)} pp`,'Illustrative threshold, not an equivalence test']
  ];
  $('pair-cards').innerHTML=cards.map(([value,label,note])=>`<article><span class="number">${esc(value)}</span><span class="label">${esc(label)}</span><span class="sub">${esc(note)}</span></article>`).join('');
  $('pair-table').innerHTML='<thead><tr><th>Pair · first minus second</th><th>Mean difference</th><th>95% CI · unadjusted</th><th>Raw p</th><th>Holm p</th><th>Decision · 5%</th><th>ERGM-draw mean range</th></tr></thead><tbody>'+pairResult.pairs.map((pair,i)=>`<tr class="${i===pairFocus?'focused-row':''}"><td><button data-pair="${i}" title="${esc(meta.cases[pair.a].label+' minus '+meta.cases[pair.b].label)}">${pairCode(pair)}</button></td><td>${pairSigned(pair.mean)} pp</td><td>${pair.estimable?`${pairSigned(pair.low)} to ${pairSigned(pair.high)}`:'Not estimable'}</td><td>${pvalue(pair.p)}</td><td>${pvalue(pair.adjusted_p)}</td><td>${comparisonVerdict(pair)}</td><td>${pairSigned(Math.min(...pair.draw_means.map(d=>d.mean)))} to ${pairSigned(Math.max(...pair.draw_means.map(d=>d.mean)))}</td></tr>`).join('')+'</tbody>';
  $('pair-table').querySelectorAll('button').forEach(button=>button.addEventListener('click',()=>{pairFocus=Number(button.dataset.pair);drawComparisons();}));
  drawComparisonForest();
}

function drawComparisonForest() {
  const pairs=pairResult.pairs;
  const width=Math.max(300,Math.floor($('pair-forest').getBoundingClientRect().width)),height=95+pairs.length*44;
  const m={l:62,r:25,t:28,b:48},w=width-m.l-m.r;
  const values=[0,-pairGap,pairGap,...pairs.flatMap(p=>[p.mean,...(p.estimable?[p.low,p.high]:[]),...p.draw_means.map(d=>d.mean)])];
  let lo=Math.min(...values),hi=Math.max(...values),pad=Math.max(.02,(hi-lo)*.09);
  lo-=pad;hi+=pad;
  const x=value=>m.l+(value-lo)/(hi-lo)*w;
  let body=`<rect x="${x(-pairGap)}" y="${m.t-12}" width="${x(pairGap)-x(-pairGap)}" height="${pairs.length*44+5}" fill="#e8efe8"/><line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${m.t-12}" y2="${height-m.b+4}"/>`;
  pairs.forEach((p,i)=>{
    const y=m.t+i*44+7;
    body+=`<text x="${m.l-14}" y="${y+4}" text-anchor="end">${pairCode(p)}</text>`;
    if(p.estimable)body+=`<path d="M${x(p.low)},${y-5} V${y+5} M${x(p.low)},${y} H${x(p.high)} M${x(p.high)},${y-5} V${y+5}" stroke="#08776f" stroke-width="2" fill="none"/>`;
    for(const draw of p.draw_means)body+=`<circle cx="${x(draw.mean)}" cy="${y+11}" r="3.5" stroke="#b65c28" fill="white"><title>${esc(draw.id)} · ${draw.graphs} graphs · ${signed(draw.mean)} pp (descriptive)</title></circle>`;
    body+=`<circle class="dot" cx="${x(p.mean)}" cy="${y}" r="${i===pairFocus?5.5:4}" fill="#08776f"><title>${pairCode(p)}: ${signed(p.mean)} pp; ${comparisonVerdict(p)}</title></circle>`;
  });
  for(let i=0;i<=4;i++){
    const value=lo+(hi-lo)*i/4;
    body+=`<text x="${x(value)}" y="${height-25}" text-anchor="middle">${fmt(value,Math.max(Math.abs(lo),Math.abs(hi))<1?2:1)}</text>`;
  }
  body+=`<text class="axis-label" x="${m.l+w/2}" y="${height-5}" text-anchor="middle">Difference in gains (percentage points)</text>`;
  $('pair-forest').innerHTML=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Paired mean differences with pointwise 95% seed confidence intervals and descriptive ERGM-draw means">${body}</svg>`;
}
