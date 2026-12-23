"""Record the exact peer-disabled design; execution status is stored with results."""
import json
from pathlib import Path
import intervention_study as study

BLOCKS = {'spread', 'aggregator', 'support', 'credit', 'refill'}


def make_plan(spec, base, catalog):
    counts = dict.fromkeys(sorted(BLOCKS), 0)
    by_size = []
    for n in spec['full']['sizes']:
        cases = [c for c in study.scenarios(spec, base, n, full=True)
                 if c['block'] in BLOCKS and c['settings']['trading-rule'] == 'Peer first']
        pairs = sum(len(study.graphs(catalog, family, n, spec['full']['replicates']))
                    for family in spec['generators']) * len(spec['full']['seeds'])
        for case in cases:
            counts[case['block']] += pairs
        by_size.append({'kiosks': n, 'new_settings': len(cases), 'matched_pairs': pairs,
                        'runs': len(cases)*pairs,
                        'settings': [{'scenario': c['id'].removesuffix('-peer'), 'block': c['block'],
                                      'changes': c['settings'] | {'sharing-mode':'No sharing',
                                          'external-mode':'External only', 'commission-subsidy-percent':0}}
                                     for c in cases]})
    total = sum(counts.values())
    return {'status':'design_specification', 'external_access_percent':50,
            'ticks':spec['full']['ticks'], 'graphs':920, 'seeds_per_graph':len(spec['full']['seeds']),
            'reference':'Existing external-only control at the same access level',
            'trading_rule':'Peer first', 'planned_runs':total, 'by_block':counts,
            'scheduled_study_runs_including_universal_benchmarks':1872000,
            'total_with_primary_extension':1872000+total,
            'optional_100_access_both_peer_modes_one_off_routing':3*total,
            'notes':['Reuse existing default refill controls instead of rerunning them.',
                     'Exclude cash hubs as requested; spread capital remains eligible.',
                     'Peer-disabled subsidies are identical to zero subsidy and are not new cases.',
                     'Use one Peer first run as the shared peer-disabled comparison for both peer-enabled routing rules.',
                     'Retain all graph-seed pairs for matched comparisons; graphs are not independent ERGM fits.',
                     'Full-coverage guarantees and rounded support duplicates may permit further verified reuse.'],
            'by_size':by_size}


if __name__ == '__main__':
    spec, base, catalog, _ = study.load(study.DEFAULT)
    plan = make_plan(spec, base, catalog)
    path = Path(__file__).with_name('configs')/'v2-peer-disabled-plan.json'
    path.write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:v for k,v in plan.items() if k!='by_size'},indent=2))
