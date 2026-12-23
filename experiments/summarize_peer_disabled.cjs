/* Public aggregate report; inference remains conditional on the synthetic library. */
'use strict';
const fs=require('node:fs'),path=require('node:path');
const stats=require('../docs/results/interventions/pairwise-stats.js');
const root=path.resolve(process.argv[2]||path.join(__dirname,'../docs/results/interventions/data'));
const read=name=>JSON.parse(fs.readFileSync(path.join(root,name),'utf8'));
const decode=table=>table.rows.map(row=>Object.fromEntries(table.fields.map((field,i)=>[field,row[i]])));
const metadata=read('metadata.json');
if(metadata.peer_disabled_runs!==715200||metadata.runs!==2587200)throw new Error('Complete peer-disabled export required.');
const cases=Object.entries(metadata.cases).filter(([name,c])=>c.paired_case&&(!name.startsWith('off-aggregator-')||name==='off-aggregator-full'||[1,2,4,8,16,24].includes(Number(name.split('-').at(-1)))));
const output=[];
for(const family of ['pooled','corrected_hub'])for(const rule of ['peer','timed']){
  const cache=new Map(),seedRows=[],graphRows=[];
  for(const [,c] of cases)for(const block of [c.block,metadata.cases[c.paired_case].block,'baseline','external']){
    if(cache.has(block))continue;
    const seeds=read(`seeds-${family}-${block}.json`);
    if(seeds.seed_ids.join(',')!==metadata.seeds.join(','))throw new Error('Seed ordering changed.');
    seedRows.push(...decode(seeds));graphRows.push(...decode(read(`graphs-${family}-${block}.json`)));cache.set(block,true);
  }
  const group=[];
  for(const [,c] of cases){
    const r=stats.peerContrasts(seedRows,graphRows,c.paired_case,0,rule,metadata.networks,metadata.seeds);
    for(const [contrast,t] of [['direct_sharing',r.direct],['difference_in_intervention_gains',r.interaction]])group.push({
      generator:family,rule,scenario:c.paired_case,label:metadata.cases[c.paired_case].label,contrast,
      mean_pp:t.mean,ci95_low_pp:t.low,ci95_high_pp:t.high,p_raw:t.p,p_holm_two_contrasts:t.adjusted_p,
      seed_blocks:r.seeds,graphs:r.graphs,eligible_sizes:r.sizes.join(';'),
      intervention_gain_with_peers:r.on.mean,intervention_gain_without_peers:r.off.mean,
      peer_disabled_routing:'Peer first; same runs reused for both peer-on rules',model_sha256:metadata.model_sha256});
  }
  const adjusted=stats.holm(group.map(r=>r.p_raw));
  group.forEach((r,i)=>{r.p_holm_all_policies_this_generator_rule=adjusted[i];output.push(r);});
}
const quote=x=>'"'+String(x??'').replaceAll('"','""')+'"';
const fields=Object.keys(output[0]);
fs.writeFileSync(path.join(root,'peer-comparisons.csv'),[fields,...output.map(row=>fields.map(f=>row[f]))].map(row=>row.map(quote).join(',')).join('\n')+'\n');
fs.writeFileSync(path.join(root,'peer-comparisons.json'),JSON.stringify({
  scope:'Matched all-eligible-size contrasts conditional on the fixed synthetic library. Pointwise seed intervals; Holm shown both within policy (two tests) and across all reported policies and two contrasts within each generator/rule. Different policy doses can have different eligible market sizes.',
  runs:metadata.runs,peer_disabled_runs:metadata.peer_disabled_runs,rows:output}));
console.log(`Exported ${output.length} matched peer comparisons.`);
