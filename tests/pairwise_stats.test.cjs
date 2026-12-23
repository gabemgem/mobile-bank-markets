// Reference probabilities/intervals checked with R 4.5.0 stats::pt/qt/t.test/p.adjust.
const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const s=require('../docs/results/interventions/pairwise-stats.js');
const near=(actual,expected,tolerance=1e-11)=>assert(Math.abs(actual-expected)<=tolerance,`${actual} != ${expected}`);

test('Student t probabilities, interval and Holm adjustment match R references',()=>{
  const expected=[1,.92139194976525451,.32987680092112504,.060002036386098336,.00076619233722864633,5.26302616233589e-9];
  [0,.1,1,2,4,10].forEach((t,i)=>near(s.twoSidedP(t,19),expected[i]));
  near(s.criticalT(19),2.0930240544083092);
  const p=s.pairedTest(Array.from({length:20},(_,i)=>i+1),Array(20).fill(0));
  near(p.mean,10.5);near(p.p,1.8835121243843e-7);
  near(p.low,7.7311894319797458);near(p.high,13.2688105680202533);
  assert.deepEqual(s.holm([.01,.04,.03]),[.03,.06,.06]);
});

test('Pairing retains common random numbers and reversing policies reverses interval',()=>{
  const a=Array.from({length:20},(_,i)=>1000*i+1);
  const b=Array.from({length:20},(_,i)=>1000*i+(i%2?1:-1));
  const ab=s.pairedTest(a,b),ba=s.pairedTest(b,a);
  near(ab.se,1/Math.sqrt(19));near(ab.mean,1);
  near(ab.p,ba.p);near(ab.low,-ba.high);near(ab.high,-ba.low);
});

test('Constant differences are not reported as certain statistical discoveries',()=>{
  const result=s.pairedTest(Array(20).fill(3),Array(20).fill(2));
  assert.equal(result.estimable,false);assert.equal(result.p,null);assert.equal(result.low,null);
  assert.deepEqual(s.holm([null,.01]),[null,.02]);
});

function fixture(){
  const ids=Array.from({length:20},(_,i)=>i+1),seeds=[],graphs=[],networks={};
  for(const n of [2,3])for(const policy of ['a','b',...(n===3?['c']:[])]){
    const base=policy==='a'?50+n:policy==='b'?50:51;
    seeds.push({n,scenario:policy,rule:'peer',graphs:2,values:ids.map((_,i)=>base+(policy==='a'?(i%2?1:-1):0))});
    for(const g of ['x','y']){
      const graph=`n${n}-${g}`;
      networks[graph]={n_nodes:n,fit_id:g};
      graphs.push({graph,scenario:policy,rule:'peer',service:base});
    }
  }
  return {ids,seeds,graphs,networks};
}

test('All family pairs share one eligible cohort and inferential n is seeds, not graphs',()=>{
  const f=fixture();
  const result=s.compare(f.seeds,f.graphs,['a','b','c'],0,'peer',f.networks,f.ids);
  assert.deepEqual(result.sizes,[3]);assert.equal(result.graphs,2);assert.equal(result.fit_draws,2);
  assert.equal(result.pairs.length,3);assert.equal(result.pairs[0].n,20);assert.equal(result.pairs[0].df,19);
  near(result.pairs[0].mean,3);
});

test('Incomplete seed vectors or partial graph cohorts cannot produce inference',()=>{
  const f=fixture();
  assert.throws(()=>s.compare(f.seeds,f.graphs.slice(1),['a','b'],2,'peer',f.networks,f.ids),/cohort/);
  f.seeds[0].values.pop();
  assert.throws(()=>s.compare(f.seeds,f.graphs,['a','b'],2,'peer',f.networks,f.ids),/cohort/);
});

test('Peer contrasts distinguish direct sharing effects from differences in intervention gains',()=>{
  const ids=Array.from({length:20},(_,i)=>i+1),seedRows=[],graphRows=[],networks={g:{n_nodes:2,fit_id:'fit'}};
  const means={spread:65,'off-spread':50,baseline:55,external:45};
  for(const rule of ['peer','timed'])for(const [scenario,service] of Object.entries(means)){
    const values=ids.map((_,i)=>service+(scenario==='spread'?(i%2?1:-1):0));
    seedRows.push({n:2,scenario,rule,graphs:1,values});
    graphRows.push({graph:'g',scenario,rule,service});
  }
  const result=s.peerContrasts(seedRows,graphRows,'spread',2,'peer',networks,ids);
  near(result.on.mean,10);near(result.off.mean,5);
  near(result.direct.mean,15);near(result.interaction.mean,5);
  assert.equal(result.direct.n,20);assert.equal(result.interaction.df,19);
  assert.equal(result.graphs,1);
  const timed=s.peerContrasts(seedRows,graphRows,'spread',2,'timed',networks,ids);
  near(timed.interaction.mean,result.interaction.mean);
});

test('Full-study highest/lowest comparison includes the whole three-placement family',()=>{
  const dir=path.join(__dirname,'../docs/results/interventions/data');
  const read=name=>JSON.parse(fs.readFileSync(path.join(dir,name),'utf8'));
  const decode=d=>d.rows.map(r=>Object.fromEntries(d.fields.map((key,i)=>[key,r[i]])));
  const metadata=read('metadata.json'),seed=read('seeds-pooled-cash-tenfold.json');
  const graphs=read('graphs-pooled-cash-tenfold.json');
  const result=s.compare(decode(seed),decode(graphs),['cash-tenfold-highest','cash-tenfold-lowest','cash-tenfold-random'],0,'peer',metadata.networks,seed.seed_ids);
  const p=result.pairs[0];
  assert.equal(result.graphs,460);assert.equal(result.fit_draws,4);
  near(p.mean,.068284746335819,1e-9);near(p.p,.028035418958764,1e-9);
  near(p.adjusted_p,.084106256876292,1e-9);assert.equal(p.significant,false);
});
