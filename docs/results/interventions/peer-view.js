/* One simulated peer-off rule is shared by both peer-on routing comparisons. */
'use strict';
let peerRequest=0;

function initPeers() {
  $('tab-peers').hidden=!meta.peer_disabled_runs;
  if(!meta.peer_disabled_runs)return;
  const policies=Object.entries(meta.cases).filter(([name,c])=>c.paired_case&&visibleScenario(name));
  $('peer-policy').innerHTML=policies.map(([,c])=>`<option value="${esc(c.paired_case)}">${esc(meta.cases[c.paired_case].label)}</option>`).join('');
  $('peer-policy').value=state.peerPolicy;
  $('peer-policy').addEventListener('change',()=>{state.peerPolicy=$('peer-policy').value;render();});
  lineCases.push('off-spread','off-support-50','off-support-100','off-credit-500','off-credit-1000');
}

async function peerBlock(family,block) {
  const key=`${family}-${block}`;
  if(!pairSeedCache.has(key))pairSeedCache.set(key,getJSON(`data/seeds-${key}.json`).then(data=>{
    if(data.seed_ids.join(',')!==meta.seeds.join(','))throw new Error('Peer comparison seed ordering differs.');
    return decode(data);
  }).catch(error=>{pairSeedCache.delete(key);throw error;}));
  if(!chunkCache.has(key))chunkCache.set(key,getJSON(`data/graphs-${key}.json`).then(decode).catch(error=>{chunkCache.delete(key);throw error;}));
  return Promise.all([pairSeedCache.get(key),chunkCache.get(key)]);
}

async function renderPeers() {
  const request=++peerRequest,name=state.peerPolicy,off='off-'+name;
  $('peer-policy').value=name;
  $('selection-note').textContent='A: intervention with sharing. B: same intervention without sharing. C: sharing without added support. D: external-only without added support. All use 50% outside access and matched graph/seed pairs.';
  const sizes=state.n?[state.n]:Array.from({length:23},(_,i)=>i+2);
  const effects=[
    {label:'Intervention gain with sharing (A − C)',color:'#08776f',value:n=>cell(name,n).service-cell('baseline',n).service},
    {label:'Intervention gain without sharing (B − D)',color:'#b65c28',value:n=>cell(off,n).service-cell('external',n).service},
    {label:'Difference in intervention gains',color:'#316a9b',value:n=>cell(name,n).service-cell('baseline',n).service-cell(off,n).service+cell('external',n).service}
  ];
  const eligible=sizes.filter(n=>cell(name,n)&&cell(off,n));
  lineChart('peer-chart',effects.map(effect=>({...effect,points:eligible.map(n=>({x:n,y:effect.value(n),title:`${n} kiosks · ${signed(effect.value(n))} pp`}))})),
    'Kiosks in market','Change in customer value served (percentage points)',{xTicks:state.n?[state.n]:[2,6,10,14,18,22,24]});
  $('peer-legend').innerHTML=effects.map(effect=>`<span><i class="swatch" style="background:${effect.color}"></i>${esc(effect.label)}</span>`).join('');
  $('peer-settings').textContent=description(name);
  $('peer-loading').textContent='Loading paired seed contrasts…';$('peer-results').innerHTML='';$('peer-download').disabled=true;
  try{
    const blocks=[meta.cases[name].block,meta.cases[off].block,'baseline','external'];
    const loaded=await Promise.all(blocks.map(block=>peerBlock(state.family,block)));
    if(request!==peerRequest||state.tab!=='peers')return;
    const result=PairwiseStats.peerContrasts(loaded.flatMap(d=>d[0]),loaded.flatMap(d=>d[1]),name,state.n,state.rule,meta.networks,meta.seeds);
    const rows=[['Intervention gain with sharing (A − C)',result.on,false],['Intervention gain without sharing (B − D)',result.off,false],
      ['Direct sharing difference under intervention (A − B)',result.direct,true],['Difference in intervention gains: (A − C) − (B − D)',result.interaction,true]];
    $('peer-results').innerHTML='<thead><tr><th>Matched contrast</th><th>Mean difference</th><th>Pointwise 95% seed CI</th><th>Holm p</th></tr></thead><tbody>'+rows.map(([label,test,adjusted])=>`<tr><td>${esc(label)}</td><td>${signed(test.mean)} pp</td><td>${test.estimable?`${pairSigned(test.low)} to ${pairSigned(test.high)}`:'No seed variation; not estimable'}</td><td>${adjusted?pvalue(test.adjusted_p):'Descriptive interval'}</td></tr>`).join('')+'</tbody>';
    $('peer-loading').textContent=`${result.graphs} common graphs · ${result.seeds} seed blocks · ${result.fit_draws} ERGM draws. Only Peer first was simulated without peers; the selected peer-on routing rule changes its sharing counterpart. Two Holm-adjusted tests cover the direct and difference-in-gains contrasts at the current filters.`;
    $('peer-download').disabled=false;
    $('peer-download').onclick=()=>downloadCSV(rows.map(([label,test,adjusted])=>({generator:state.family,routing_with_peers:state.rule,routing_without_peers:'Peer first (reused)',policy:name,
      market_size:state.n||'common eligible sizes',contrast:label,mean_pp:test.mean,ci_low:test.low,ci_high:test.high,p_holm:adjusted?test.adjusted_p:null,
      seed_blocks:result.seeds,graphs:result.graphs,scope:'Conditional simulation uncertainty; pointwise CI; two-test Holm family for direct and interaction contrasts'})),`peer-comparisons-${state.family}-${name}-${state.rule}.csv`);
  }catch(error){if(request===peerRequest&&state.tab==='peers')$('peer-loading').textContent=error.message;}
}
