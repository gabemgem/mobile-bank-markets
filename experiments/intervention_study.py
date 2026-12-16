"""Resource-aware v2 intervention pilot, full design and workload-specific timing."""
import argparse
import csv
import hashlib
import itertools
import json
from pathlib import Path
import random
import statistics as stats

import policy_study as core
import run_experiments as h

DEFAULT = h.ABM/'experiments/configs/v2-interventions.json'
DISABLED = {'cash-hub-mode':'Disabled','cash-hub-selection':'Highest degree','aggregator-coverage-count':0,
            'service-support-percent':0,'float-credit-limit':0,'trading-rule':'Peer first'}
BURDEN = ['initial_support_cash','initial_support_efloat','hub_cash_injected','hub_efloat_injected',
          'aggregator_cash_injected','aggregator_efloat_injected','aggregator_refills',
          'cash_hub_degree','cash_hub_demand_weight','aggregator_served','service_supported',
          'service_support_kiosk_ticks','supported_trips','avoided_closure_ticks',
          'credit_drawn','credit_repaid','credit_outstanding','credit_peak_outstanding','credit_exposure_ticks','credit_limit_total']


def load(path):
    spec = json.loads(path.read_text())
    original = json.loads(path.with_name(spec['base_config']).read_text())
    base = original['base'] | DISABLED | {'sharing-mode':'Network sharing','external-mode':'Peers then external','commission-subsidy-percent':0}
    with (h.ABM/'synthetic-networks/networks.csv').open(newline='',encoding='utf-8') as source:
        catalog = list(csv.DictReader(source))
    if spec['version']!=1 or set(spec['generators'])!={'pooled','corrected_hub'}:
        raise ValueError('Expected the two public synthetic generators')
    files = [path,path.with_name(spec['base_config']),Path(__file__),Path(h.__file__),
             h.ABM/'MobileBankMarkets_v2.nlogox',h.ABM/'experiments/BatchRunner.java']
    files += [h.ABM/'synthetic-networks'/name for name in ['networks.csv','nodes.csv','edges.csv']]
    identity = {'spec':spec,'base':base,'sha256':{p.relative_to(h.ABM).as_posix():core.digest(p) for p in files}}
    identity['fingerprint'] = hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    return spec,base,catalog,identity


def scenarios(spec,base,n,full=False,stress=False):
    cases = [('baseline','baseline',{})]
    for mode in ['Tenfold','Unlimited']:
        for selection in ['Highest degree','Random','Lowest degree']:
            cases.append((f"cash-{mode.lower()}-{selection.split()[0].lower()}",f'cash-{mode.lower()}',
                          {'cash-hub-mode':mode,'cash-hub-selection':selection}))
    cases.append(('spread','spread',{'cash-hub-mode':'Spread capital'}))
    for count in sorted({x for x in spec['aggregator_counts'] if x<=n}|{n}):
        cases.append((f'aggregator-{count}','aggregator',{'aggregator-coverage-count':count}))
    for percent in spec['service_support_percentages']:
        cases.append((f'support-{percent}','support',{'service-support-percent':percent}))
    for limit in spec['float_credit_limits']:
        cases.append((f'credit-{limit}','credit',{'float-credit-limit':limit}))
    refill = {'low-balance-percent':spec['refill_triggers'],'target-balance-percent':spec['refill_targets'],
              'minimum-reserve':spec['minimum_reserves']}
    if full:
        settings = [dict(zip(refill,values)) for values in itertools.product(*refill.values())]
    else:
        settings = [{name:value} for name,values in refill.items() for value in values if value!=base[name]]
    if stress:
        settings.append({'low-balance-percent':35,'target-balance-percent':40,'minimum-reserve':200})
    seen = set()
    for change in settings:
        effective = {name:change.get(name,base[name]) for name in refill}
        key = tuple(effective.values())
        if key==tuple(base[name] for name in refill) or key in seen:
            continue
        if effective['target-balance-percent']<=effective['low-balance-percent']:
            raise ValueError('Refill target must exceed trigger')
        seen.add(key)
        cases.append(('refill-'+'-'.join(map(str,key)),'refill',effective))
    result = []
    for rule in spec['rules']:
        suffix = 'peer' if rule=='Peer first' else 'timed'
        result.extend({'id':f'{name}-{suffix}','block':block,'settings':change|{'trading-rule':rule}} for name,block,change in cases)
    return result


def graphs(catalog,generator,n,replicates):
    selected = sorted((r for r in catalog if r['generator']==generator and int(r['n_nodes'])==n
                       and int(r['replicate']) in replicates),key=lambda r:int(r['replicate']))
    if len(selected)!=len(replicates):
        raise ValueError('Incomplete synthetic graph selection')
    return selected


def design(spec,base,selected,seeds,ticks,full=False,stress=False):
    n = int(selected[0]['n_nodes'])
    rows = []
    for case in scenarios(spec,base,n,full,stress):
        cfg = {'model_version':'v2','mode':'grid','ticks':ticks,'seeds':seeds,
               'base':base|case['settings']|{'requests-per-tick':2*n},
               'parameters':{'selected-market':[selected[0]['network_id']]}}
        prototypes,rejected = h.build_design(cfg)
        if rejected:
            raise ValueError('Invalid intervention controls')
        for index,graph in enumerate(selected):
            point = f"{case['id']}-g{index:02d}"
            for prototype in prototypes:
                rows.append(prototype|{'point_id':point,'run_id':f"{point}-s{prototype['model-seed']}",
                    'selected-market':graph['network_id'],'scenario':case['id'],'block':case['block'],
                    'generator':graph['generator'],'n_nodes':n,'fit_id':graph['fit_id']})
    return rows


def config(identity,seeds,ticks):
    return {'model_version':'v2','mode':'grid','ticks':ticks,'seeds':seeds,'parameters':{},
            'warmup_runs':2,'checkpoints':[t for t in [100,200,1000] if t<=ticks],
            'intervention_identity':identity}


def prepare(spec,base,catalog,identity,out):
    path = out/'plan.json'
    if out.exists() and any(out.iterdir()) and (not path.exists() or json.loads(path.read_text())['fingerprint']!=identity['fingerprint']):
        raise ValueError('Inputs changed or plan folder is nonempty; use a new plan directory')
    batches = []
    for phase in ['pilot','full']:
        setting = spec[phase]
        for generator in spec['generators']:
            for n in setting['sizes']:
                selected = graphs(catalog,generator,n,setting['replicates'])
                count = len(scenarios(spec,base,n,phase=='full'))*len(selected)*len(setting['seeds'])
                design(spec,base,selected[:1],setting['seeds'][:1],setting['ticks'],phase=='full')
                if count>50000:
                    raise ValueError('Batch exceeds 50,000 runs')
                batches.append({'batch':f'{generator}-n{n:02d}','phase':phase,'generator':generator,'n':n,'runs':count})
    plan = identity|{'batches':batches,'totals':{phase:sum(b['runs'] for b in batches if b['phase']==phase) for phase in ['pilot','full']}}
    out.mkdir(parents=True,exist_ok=True)
    core.save_json(path,plan)
    h.write_csv(out/'batches.csv',batches)
    print(json.dumps(plan['totals']),flush=True)
    return plan


def timing_design(spec,base,catalog):
    rows = []
    setting = spec['timing']
    for generator in spec['generators']:
        for n in setting['sizes']:
            if setting['graph_selection']!='density-extremes':
                raise ValueError('Timing must cover sparse/dense endpoint graphs')
            available = sorted((r for r in catalog if r['generator']==generator and int(r['n_nodes'])==n),
                               key=lambda r:(float(r['density']),r['network_id']))
            selected = [available[0],available[-1]]
            for ticks in setting['horizons']:
                for row in design(spec,base,selected,setting['seeds'],ticks,stress=True):
                    prefix = f'{generator}-n{n:02d}-t{ticks}-'
                    rows.append(row|{'point_id':prefix+row['point_id'],'run_id':prefix+row['run_id']})
    random.Random(setting['order_seed']).shuffle(rows)
    return rows


def estimates(spec,base,catalog,identity,plan,timing):
    manifest = json.loads((timing/'manifest.json').read_text())
    if manifest['config']['intervention_identity']!=identity:
        raise ValueError('Timing inputs differ from the current plan')
    rows = timing_design(spec,base,catalog)
    h.select_model('v2')
    attempts = h.read_attempts(timing/'attempts.csv')
    if set(attempts)!={r['run_id'] for r in rows} or any(r['status']!='ok' for r in attempts.values()):
        raise ValueError('Complete successful timing runs required')
    rows = [r|attempts[r['run_id']] for r in rows]
    measured = json.loads((timing/'timing.json').read_text())
    overhead = max(0,measured['compile_seconds']+measured['engine_wall_seconds']-sum(float(r['seconds']) for r in rows))
    result = []
    for batch in plan['batches']:
        setting = spec[batch['phase']]
        n = batch['n']; ticks = setting['ticks']
        nearest = min(spec['timing']['sizes'],key=lambda size:abs(size-n))
        expected = allowance = 0
        for case in scenarios(spec,base,n,batch['phase']=='full'):
            sample = [float(r['seconds']) for r in rows if r['generator']==batch['generator'] and r['n_nodes']==nearest
                      and r['ticks']==ticks and r['block']==case['block'] and r['trading-rule']==case['settings']['trading-rule']]
            if not sample:
                raise ValueError('Missing timing block or exact horizon')
            scale = max(1,n/nearest)
            cost = stats.mean(sample)*scale
            reps = len(setting['replicates'])*len(setting['seeds'])
            expected += reps*cost
            allowance += reps*max(1.5*cost,max(sample)*scale)
        result.append(batch|{'estimated_seconds':expected+overhead,'planning_seconds':allowance+overhead})
    return {'measured_runs':len(rows),'benchmark_wall_seconds':measured['compile_seconds']+measured['engine_wall_seconds'],
            'batches':result,'totals':{phase:{'runs':plan['totals'][phase],
                'estimated_seconds':sum(r['estimated_seconds'] for r in result if r['phase']==phase),
                'planning_seconds':sum(r['planning_seconds'] for r in result if r['phase']==phase)} for phase in ['pilot','full']},
            'caveat':'Serial machine-specific block-level planning estimates, not confidence bounds. Exact measured horizon; '
                     'nearest size with upward scaling, same generator, routing rule and mechanism. Parameter combinations and graph structure vary within blocks. '
                     'Full factorial refill combinations are bracketed by OAT and a stress case, not timed exhaustively.'}


def pilot_summary(spec,base,catalog,identity,out):
    all_rows = []
    for generator in spec['generators']:
        for n in spec['pilot']['sizes']:
            folder = out/'pilot'/f'{generator}-n{n:02d}'
            if json.loads((folder/'config.json').read_text())['intervention_identity']!=identity:
                raise ValueError('Pilot identity mismatch')
            planned = design(spec,base,graphs(catalog,generator,n,spec['pilot']['replicates']),spec['pilot']['seeds'],spec['pilot']['ticks'])
            h.select_model('v2'); attempts = h.read_attempts(folder/'attempts.csv')
            if set(attempts)!={r['run_id'] for r in planned} or any(r['status']!='ok' for r in attempts.values()):
                raise ValueError('Pilot is incomplete')
            sample = [r|attempts[r['run_id']] for r in planned]
            baseline = {(r['selected-market'],r['model-seed'],r['trading-rule']):r for r in sample if r['block']=='baseline'}
            for row in sample:
                original = baseline[row['selected-market'],row['model-seed'],'Peer first']
                same_rule = baseline[row['selected-market'],row['model-seed'],row['trading-rule']]
                for field in ['requested_count','deposit_requested_value','withdrawal_requested_value']:
                    if row[field]!=original[field]:
                        raise ValueError('Demand differs across paired interventions')
                customer_cash = float(row['deposit_served_value'])-float(row['withdrawal_served_value'])
                expected_cash = n*base['starting-balance']+float(row['initial_support_cash'])+customer_cash+float(row['net_external_cash'])+float(row['subsidy_spent'])+float(row['hub_cash_injected'])+float(row['aggregator_cash_injected'])
                expected_float = n*base['starting-balance']+float(row['initial_support_efloat'])-customer_cash-float(row['net_external_cash'])+float(row['hub_efloat_injected'])+float(row['aggregator_efloat_injected'])+float(row['credit_drawn'])-float(row['credit_repaid'])
                if abs(float(row['final_cash'])-expected_cash)>1e-5 or abs(float(row['final_efloat'])-expected_float)>1e-5:
                    raise ValueError('Intervention capital ledgers do not reconcile')
                if abs(float(row['credit_outstanding'])-float(row['credit_drawn'])+float(row['credit_repaid']))>1e-5:
                    raise ValueError('Outstanding float liability does not reconcile')
                if float(row['aggregator_served'])==n and abs(float(row['service_pct'])-100)>1e-8:
                    raise ValueError('Full aggregator coverage failed its guarantee')
                row['gain_vs_peer_first'] = float(row['service_pct'])-float(original['service_pct'])
                row['gain_vs_same_rule'] = float(row['service_pct'])-float(same_rule['service_pct'])
            groups = {}
            for row in sample:
                groups.setdefault(row['scenario'],[]).append(row)
            for name,group in groups.items():
                record = {'generator':generator,'n':n,'scenario':name,'block':group[0]['block'],'paired_runs':len(group)}
                for metric in ['service_pct','gain_vs_peer_first','gain_vs_same_rule','closed_share']+BURDEN:
                    values = [float(r[metric]) for r in group]
                    record[metric] = stats.mean(values)
                    if metric.startswith('gain_'):
                        record[metric+'_sd'] = stats.stdev(values)
                all_rows.append(record)
    h.write_csv(out/'pilot-summary.csv',all_rows)
    print(f'Summarized {sum(r["paired_runs"] for r in all_rows)} successful pilot runs. No price-based cost ranking implied.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare','benchmark','estimate','pilot','full','summarize'])
    parser.add_argument('--config',type=Path,default=DEFAULT)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--timing-out',type=Path)
    parser.add_argument('--batch')
    parser.add_argument('--resume',action='store_true');parser.add_argument('--dry-run',action='store_true')
    parser.add_argument('--java');parser.add_argument('--javac')
    parser.add_argument('--netlogo-home',type=Path,default=Path('C:/Program Files/NetLogo 7.0.3'))
    args = parser.parse_args()
    spec,base,catalog,identity = load(args.config)
    if args.action=='prepare':
        prepare(spec,base,catalog,identity,args.out);return
    plan = json.loads((args.out/'plan.json').read_text())
    if plan['fingerprint']!=identity['fingerprint']:
        raise ValueError('Inputs changed; prepare a new plan/output folder')
    if args.action in ['benchmark','estimate'] and not args.timing_out:
        raise ValueError('--timing-out is required')
    if args.action=='benchmark':
        rows = timing_design(spec,base,catalog)
        cfg = config(identity,spec['timing']['seeds'],max(spec['timing']['horizons']))
        args.out = args.timing_out
        raise SystemExit(h.execute_design(cfg,rows,[],args))
    if args.action=='estimate':
        report = estimates(spec,base,catalog,identity,plan,args.timing_out)
        core.save_json(args.out/'runtime-estimates.json',report)
        print(json.dumps({k:v for k,v in report.items() if k!='batches'},indent=2));return
    if args.action=='summarize':
        pilot_summary(spec,base,catalog,identity,args.out);return
    selected_batches = [b for b in plan['batches'] if b['phase']==args.action and (not args.batch or b['batch']==args.batch)]
    if not selected_batches or (args.action=='full' and not args.batch):
        raise ValueError('Full execution requires an explicit --batch ID; pilot can run all its batches')
    root = args.out
    setting = spec[args.action]
    for batch in selected_batches:
        rows = design(spec,base,graphs(catalog,batch['generator'],batch['n'],setting['replicates']),setting['seeds'],setting['ticks'],args.action=='full')
        args.out = root/args.action/batch['batch']
        if h.execute_design(config(identity,setting['seeds'],setting['ticks']),rows,[],args):
            raise SystemExit(1)


if __name__=='__main__':
    main()
