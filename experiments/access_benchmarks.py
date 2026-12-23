"""Universal outside-provider access, with and without peer sharing."""
from types import SimpleNamespace
import sys
import external_controls as matched
import intervention_study as study
import run_experiments as h

RUNS = 73600
CASES = {
    'access100-external': {'external-access-percent': 100, 'sharing-mode': 'No sharing', 'external-mode': 'External only'},
    'access100-sharing': {'external-access-percent': 100, 'sharing-mode': 'Network sharing', 'external-mode': 'Peers then external'},
}


def design(spec, base, selected):
    prototypes = matched.design(spec, base, selected)
    return [row | change | {
        'point_id': row['point_id'].replace('external-', name+'-', 1),
        'run_id': row['run_id'].replace('external-', name+'-', 1),
        'scenario': row['scenario'].replace('external-', name+'-', 1), 'block': 'access100'}
        for name, change in CASES.items() for row in prototypes]


def batch(args):
    spec, base, catalog, identity = study.load(study.DEFAULT)
    family, size = args.batch.rsplit('-n', 1)
    selected = study.graphs(catalog, family, int(size), spec['full']['replicates'])
    cfg = study.config(identity, spec['full']['seeds'], spec['full']['ticks'])
    cfg['universal_access_benchmarks'] = CASES
    return h.execute_design(cfg, design(spec, base, selected), [], SimpleNamespace(
        out=args.out/'full'/args.batch, resume=True, dry_run=False,
        java=args.java, javac=args.javac, netlogo_home=args.netlogo_home))


if __name__ == '__main__':
    args = matched.parse_args(__doc__)
    sys.exit(matched.run(args, script_name='access_benchmarks.py', runs=RUNS, wait_for=args.wait_for)
             if args.command == 'run' else batch(args))
