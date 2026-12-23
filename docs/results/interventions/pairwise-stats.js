/* Paired Monte Carlo inference conditional on the fixed synthetic network library. */
'use strict';
const PairwiseStats = (() => {
  const mean = xs => xs.reduce((sum,x)=>sum+x,0)/xs.length;

  function logGamma(z) {
    const c=[676.5203681218851,-1259.1392167224028,771.3234287776531,-176.6150291621406,12.507343278686905,-.13857109526572012,9.984369578019572e-6,1.5056327351493116e-7];
    if(z<.5)return Math.log(Math.PI)-Math.log(Math.sin(Math.PI*z))-logGamma(1-z);
    z-=1;let x=.99999999999980993;
    c.forEach((v,i)=>{x+=v/(z+i+1);});
    const t=z+7.5;
    return .9189385332046727+(z+.5)*Math.log(t)-t+Math.log(x);
  }

  function betaFraction(a,b,x) {
    const tiny=1e-300;
    let c=1,d=1-(a+b)*x/(a+1);
    if(Math.abs(d)<tiny)d=tiny;
    d=1/d;let h=d;
    for(let m=1;m<=300;m++){
      let aa=m*(b-m)*x/((a+2*m-1)*(a+2*m));
      d=1+aa*d;if(Math.abs(d)<tiny)d=tiny;
      c=1+aa/c;if(Math.abs(c)<tiny)c=tiny;
      d=1/d;h*=d*c;
      aa=-(a+m)*(a+b+m)*x/((a+2*m)*(a+2*m+1));
      d=1+aa*d;if(Math.abs(d)<tiny)d=tiny;
      c=1+aa/c;if(Math.abs(c)<tiny)c=tiny;
      d=1/d;const delta=d*c;h*=delta;
      if(Math.abs(delta-1)<3e-14)return h;
    }
    throw new Error('Student t calculation did not converge.');
  }

  function regularizedBeta(x,a,b) {
    if(x<=0)return 0;if(x>=1)return 1;
    const front=Math.exp(logGamma(a+b)-logGamma(a)-logGamma(b)+a*Math.log(x)+b*Math.log1p(-x));
    const result=x<(a+1)/(a+b+2)?front*betaFraction(a,b,x)/a:1-front*betaFraction(b,a,1-x)/b;
    return Math.max(0,Math.min(1,result));
  }

  function twoSidedP(t,df) {
    if(!(df>0))throw new Error('Positive degrees of freedom required.');
    return regularizedBeta(df/(df+t*t),df/2,.5);
  }

  function criticalT(df,alpha=.05) {
    let lo=0,hi=2;
    while(twoSidedP(hi,df)>alpha)hi*=2;
    for(let i=0;i<70;i++){
      const mid=(lo+hi)/2;
      if(twoSidedP(mid,df)>alpha)lo=mid;else hi=mid;
    }
    return (lo+hi)/2;
  }

  function pairedTest(a,b) {
    if(a.length!==b.length || a.length<2 || [...a,...b].some(x=>!Number.isFinite(x)))throw new Error('Complete finite paired seeds required.');
    const differences=a.map((x,i)=>x-b[i]),n=differences.length,effect=mean(differences);
    const variance=differences.reduce((sum,x)=>sum+(x-effect)**2,0)/(n-1);
    const se=Math.sqrt(variance/n);
    if(se<1e-12)return {mean:effect,mean_a:mean(a),mean_b:mean(b),se,n,df:n-1,p:null,low:null,high:null,estimable:false};
    const critical=criticalT(n-1);
    return {mean:effect,mean_a:mean(a),mean_b:mean(b),se,n,df:n-1,
      p:twoSidedP(effect/se,n-1),low:effect-critical*se,high:effect+critical*se,estimable:true};
  }

  function holm(pvalues) {
    const ordered=pvalues.map((p,i)=>({p:p===null?1:p,i})).sort((a,b)=>a.p-b.p);
    const adjusted=Array(pvalues.length);let previous=0;
    ordered.forEach(({p,i},rank)=>{previous=Math.max(previous,Math.min(1,p*(pvalues.length-rank)));adjusted[i]=pvalues[i]===null?null:previous;});
    return adjusted;
  }

  function compare(seedRows,graphRows,policies,size,rule,networks,seedIds,gap=.1) {
    if(policies.length<2 || policies.length>6 || new Set(policies).size!==policies.length)throw new Error('Choose 2–6 distinct interventions.');
    if(seedIds.length<2 || new Set(seedIds).size!==seedIds.length)throw new Error('Distinct matched seed IDs required.');
    const index=new Map(seedRows.filter(r=>r.rule===rule && policies.includes(r.scenario)).map(r=>[`${r.scenario}|${r.n}`,r]));
    const sizes=(size?[size]:Array.from({length:23},(_,i)=>i+2)).filter(n=>policies.every(policy=>index.has(`${policy}|${n}`)));
    if(!sizes.length)throw new Error('These interventions have no common eligible market sizes. Remove a comparator or change market size.');
    const graphMaps=new Map(policies.map(policy=>[policy,new Map(graphRows.filter(r=>r.rule===rule && r.scenario===policy && sizes.includes(networks[r.graph].n_nodes)).map(r=>[r.graph,r]))]));
    const graphIds=[...graphMaps.get(policies[0]).keys()].filter(id=>policies.every(policy=>graphMaps.get(policy).has(id)));
    if(!graphIds.length)throw new Error('No common graph outcomes found.');
    const weights=new Map(sizes.map(n=>[n,graphIds.filter(id=>networks[id].n_nodes===n).length]));
    const values=new Map();
    for(const policy of policies){
      const totals=Array(seedIds.length).fill(0);
      for(const n of sizes){
        const row=index.get(`${policy}|${n}`);
        if(row.graphs!==weights.get(n) || row.values.length!==seedIds.length)throw new Error('Seed summaries and common graph cohort do not match.');
        row.values.forEach((x,i)=>{totals[i]+=x*row.graphs;});
      }
      values.set(policy,totals.map(x=>x/graphIds.length));
    }
    const pairs=[];
    for(let i=0;i<policies.length;i++)for(let j=i+1;j<policies.length;j++){
      const a=policies[i],b=policies[j],test=pairedTest(values.get(a),values.get(b));
      const groups=new Map(),differences=[];
      for(const id of graphIds){
        const diff=graphMaps.get(a).get(id).service-graphMaps.get(b).get(id).service;
        differences.push(diff);
        const fit=networks[id].fit_id;
        if(!groups.has(fit))groups.set(fit,[]);
        groups.get(fit).push(diff);
      }
      if(Math.abs(mean(differences)-test.mean)>2e-5)throw new Error('Seed-block and graph-mean contrasts disagree.');
      pairs.push({a,b,...test,graph_count:graphIds.length,
        a_better:100*differences.filter(x=>x>gap).length/graphIds.length,
        b_better:100*differences.filter(x=>x < -gap).length/graphIds.length,
        draw_means:[...groups].map(([id,xs])=>({id,mean:mean(xs),graphs:xs.length})),
        small_gap:Math.abs(test.mean)<gap});
    }
    const adjusted=holm(pairs.map(p=>p.p));
    pairs.forEach((pair,i)=>{pair.adjusted_p=adjusted[i];pair.significant=pair.adjusted_p!==null && pair.adjusted_p<.05;});
    return {pairs,sizes,graphs:graphIds.length,seeds:seedIds.length,seed_values:Object.fromEntries(values),graph_ids:graphIds,
      fit_draws:new Set(graphIds.map(id=>networks[id].fit_id)).size,gap};
  }

  function peerContrasts(seedRows,graphRows,policy,size,rule,networks,seedIds) {
    const off='off-'+policy;
    const cohort=compare(seedRows,graphRows,[policy,off,'baseline','external'],size,rule,networks,seedIds);
    const values=cohort.seed_values;
    const difference=(a,b)=>values[a].map((x,i)=>x-values[b][i]);
    const onGain=difference(policy,'baseline'),offGain=difference(off,'external');
    const direct=pairedTest(values[policy],values[off]);
    const interaction=pairedTest(onGain,offGain);
    const adjusted=holm([direct.p,interaction.p]);
    [direct,interaction].forEach((test,i)=>{test.adjusted_p=adjusted[i];});
    return {direct,interaction,on:pairedTest(onGain,onGain.map(()=>0)),off:pairedTest(offGain,offGain.map(()=>0)),
      sizes:cohort.sizes,graphs:cohort.graphs,seeds:cohort.seeds,fit_draws:cohort.fit_draws};
  }

  return {pairedTest,holm,compare,peerContrasts,twoSidedP,criticalT};
})();
if(typeof module!=='undefined' && module.exports)module.exports=PairwiseStats;
