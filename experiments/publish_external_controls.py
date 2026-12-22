"""Wait for matched controls, validate their export, and refresh local dashboard data."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time

import run_experiments as h
from run_intervention_pool import save, now


def records(path, keys):
    table = json.loads(path.read_text(encoding='utf-8'))
    rows = [dict(zip(table['fields'], row)) for row in table['rows']]
    return {tuple(row[k] for k in keys): row for row in rows}


def verify(previous, exported, *, intervention_runs=1688000, control_runs=36800):
    """Adding a reference must preserve every existing outcome and paired contrast."""
    for old_path in previous.glob('*.json'):
        if not old_path.name.startswith(('graphs-', 'seeds-')) and old_path.name != 'summaries.json':
            continue
        keys = ['graph', 'scenario', 'rule'] if old_path.name.startswith('graphs-') else ['n', 'scenario', 'rule']
        if old_path.name == 'summaries.json':
            keys = ['family'] + keys
        old = records(old_path, keys)
        new = records(exported/old_path.name, keys)
        for key, row in old.items():
            if key not in new or any(new[key].get(field) != value for field, value in row.items()):
                raise ValueError(f'Existing exported result changed: {old_path.name}: {key}')
    for family in ['pooled', 'corrected_hub']:
        external = records(exported/f'graphs-{family}-external.json', ['graph', 'rule'])
        for path in exported.glob(f'graphs-{family}-*.json'):
            for (graph, _, rule), row in records(path, ['graph', 'scenario', 'rule']).items():
                expected = row['service'] - external[graph, rule]['service']
                if not math.isclose(row['gain_external'], expected, abs_tol=2e-6):
                    raise ValueError(f'External gain is not paired: {path.name}: {graph}')
        if any(abs(row['gain_external']) > 1e-9 for row in external.values()):
            raise ValueError('External control must have zero gain against itself')
    metadata = json.loads((exported/'metadata.json').read_text(encoding='utf-8'))
    if metadata['runs'] != intervention_runs + control_runs or metadata['external_control_runs'] != control_runs:
        raise ValueError('Incorrect final run count')


def main(args):
    status_path = args.controls/'publication.json'
    save(status_path, {'state': 'waiting', 'updated_utc': now()})
    while True:
        status = json.loads((args.controls/'status.json').read_text(encoding='utf-8'))
        if status['state'] == 'failed':
            raise ValueError('Control run failed; dashboard data have not been replaced')
        if status['state'] == 'complete':
            break
        if not args.wait:
            raise ValueError('Controls are still running; use --wait or retry after completion')
        time.sleep(15)
    exported = args.controls/'dashboard-export'
    save(status_path, {'state': 'validating', 'updated_utc': now()})
    subprocess.run([sys.executable, '-X', 'utf8', '-u', str(h.ABM/'experiments/analyze_interventions.py'),
                    '--source', str(args.source), '--controls', str(args.controls), '--dest', str(exported)], check=True)
    verify(args.previous, exported)
    # Every file is complete before exposure; metadata is replaced last.
    for path in sorted(exported.iterdir(), key=lambda p: p.name == 'metadata.json'):
        target = args.dest/path.name
        temporary = target.with_suffix(target.suffix+'.tmp')
        shutil.copy2(path, temporary)
        temporary.replace(target)
    save(status_path, {'state': 'complete', 'updated_utc': now(), 'runs': 1724800,
                       'checks': ['Original summary, graph and seed exports preserved',
                                  'All external gains paired by graph and routing',
                                  'All raw designs, demand and financial ledgers validated']})
    print('Validated external-only controls are now the local dashboard default.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--dest', type=Path, default=h.ABM/'docs/results/interventions/data')
    parser.add_argument('--wait', action='store_true')
    args = parser.parse_args()
    try:
        main(args)
    except Exception as error:
        save(args.controls/'publication.json', {'state': 'failed', 'updated_utc': now(), 'error': str(error)})
        raise
