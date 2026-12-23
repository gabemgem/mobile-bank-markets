"""Matched 50% and 100% commission subsidies for the unified policy evaluation."""
from types import SimpleNamespace
import sys

import external_controls as matched
import intervention_study as study
import run_experiments as h

LEVELS = (50, 100)
RUNS = 73600


def design(spec, base, selected):
    """Reuse matching logic; change only subsidy and the rebalancing channel."""
    prototypes = matched.design(spec, base, selected)
    return [row | {'point_id': row['point_id'].replace('external-', f'subsidy-{level}-', 1),
                   'run_id': row['run_id'].replace('external-', f'subsidy-{level}-', 1),
                   'scenario': row['scenario'].replace('external-', f'subsidy-{level}-', 1),
                   'block': 'subsidy', 'sharing-mode': base['sharing-mode'],
                   'external-mode': base['external-mode'], 'commission-subsidy-percent': level}
            for level in LEVELS for row in prototypes]


def batch(args):
    spec, base, catalog, identity = study.load(study.DEFAULT)
    family, size = args.batch.rsplit('-n', 1)
    selected = study.graphs(catalog, family, int(size), spec['full']['replicates'])
    cfg = study.config(identity, spec['full']['seeds'], spec['full']['ticks'])
    cfg['matched_subsidies'] = list(LEVELS)
    return h.execute_design(cfg, design(spec, base, selected), [], SimpleNamespace(
        out=args.out/'full'/args.batch, resume=True, dry_run=False,
        java=args.java, javac=args.javac, netlogo_home=args.netlogo_home))


if __name__ == '__main__':
    args = matched.parse_args(__doc__)
    sys.exit(matched.run(args, script_name='subsidy_study.py', runs=RUNS)
             if args.command == 'run' else batch(args))
