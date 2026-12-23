"""Wait for matched controls, validate their export, and refresh local dashboard data."""
import argparse
import json
import math
import os
import re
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


def verify(previous, exported, *, intervention_runs=1688000, control_runs=36800, subsidy_runs=0, access_runs=0, peer_disabled_runs=0):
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
        universal = {}
        if access_runs:
            rows = records(exported/f'graphs-{family}-access100.json', ['graph', 'scenario', 'rule'])
            universal = {(graph, rule): row for (graph, scenario, rule), row in rows.items() if scenario == 'access100-external'}
        for path in exported.glob(f'graphs-{family}-*.json'):
            for (graph, _, rule), row in records(path, ['graph', 'scenario', 'rule']).items():
                expected = row['service'] - external[graph, rule]['service']
                if not math.isclose(row['gain_external'], expected, abs_tol=2e-6):
                    raise ValueError(f'External gain is not paired: {path.name}: {graph}')
                if access_runs:
                    expected_universal = row['service'] - universal[graph, rule]['service']
                    if not math.isclose(row['gain_universal'], expected_universal, abs_tol=2e-6):
                        raise ValueError('Universal-access gain is not paired')
        if any(abs(row['gain_external']) > 1e-9 for row in external.values()):
            raise ValueError('External control must have zero gain against itself')
    metadata = json.loads((exported/'metadata.json').read_text(encoding='utf-8'))
    if metadata['runs'] != intervention_runs + control_runs + subsidy_runs + access_runs + peer_disabled_runs or metadata['external_control_runs'] != control_runs + access_runs // 2:
        raise ValueError('Incorrect final run count')
    if metadata.get('universal_access_runs', 0) != access_runs:
        raise ValueError('Incorrect universal-access count')
    if metadata.get('subsidy_runs', 0) != subsidy_runs:
        raise ValueError('Incorrect final run count')
    if metadata.get('peer_disabled_runs', 0) != peer_disabled_runs:
        raise ValueError('Incorrect peer-disabled run count')
    if peer_disabled_runs:
        verify_off_reuse(exported)


def verify_off_reuse(exported):
    """Both routing views must use exactly the same off outcomes and seed vectors."""
    for path in exported.glob('graphs-*-off-*.json'):
        rows = records(path, ['graph', 'scenario', 'rule'])
        for (graph, scenario, rule), row in rows.items():
            other = rows.get((graph, scenario, 'timed' if rule == 'peer' else 'peer'))
            same_fields = [k for k in row if k not in {'rule', 'gain_rule', 'gain_external', 'gain_universal'}]
            if other is None or any(row[k] != other[k] for k in same_fields):
                raise ValueError(f'Peer-disabled routing views differ: {path.name}: {graph}')
            for field in ['peer_trades', 'subsidy']:
                if row[field] != 0:
                    raise ValueError('Peer-disabled output contains peer activity')
    for path in exported.glob('seeds-*-off-*.json'):
        rows = records(path, ['n', 'scenario', 'rule'])
        for (n, scenario, rule), row in rows.items():
            other = rows.get((n, scenario, 'timed' if rule == 'peer' else 'peer'))
            if other is None or row['values'] != other['values'] or row['graphs'] != other['graphs']:
                raise ValueError('Peer-disabled seed reuse differs between routing views')



def refresh_site_counts(metadata):
    """Update landing-page totals only after the expanded data are validated."""
    if not metadata.get('subsidy_runs') and not metadata.get('universal_access_runs') and not metadata.get('peer_disabled_runs'):
        return
    index = h.ABM/'docs/results/index.html'
    text = index.read_text(encoding='utf-8')
    text = re.sub(r'COMPANY-FUNDED INTERVENTIONS · [\d,]+ RUNS',
                  f"COMPANY-FUNDED INTERVENTIONS · {metadata['runs']:,} RUNS", text)
    index.write_text(text, encoding='utf-8', newline='\n')
    dashboard=h.ABM/'docs/results/interventions/index.html'
    text=dashboard.read_text(encoding='utf-8')
    text=re.sub(r'(<b id="run-count">)[\d,]+(</b>)',lambda m:m[1]+f"{metadata['runs']:,}"+m[2],text)
    text=re.sub(r'<meta name="description" content="[^"]*">',
                f'<meta name="description" content="Explore {metadata["runs"]:,} matched simulations of liquidity policies, outside access and sharing enabled or disabled.">',text)
    dashboard.write_text(text,encoding='utf-8',newline='\n')
    readme = h.ABM/'README.md'
    text = readme.read_text(encoding='utf-8')
    text = re.sub(r'[\d,]+ intervention simulations of cash hubs',
                  f"{metadata['intervention_runs']:,} intervention simulations of cash hubs", text)
    text = text.replace('float credit and refill settings', 'float credit, refill settings and commission subsidies')
    text = re.sub(r'plus\s+[\d,]+\s+matched external-only controls',
                  f"plus {metadata['external_control_runs']:,} matched external-only controls", text)
    if metadata.get('peer_disabled_runs'):
        text = re.sub(r'\s*The study includes [\d,]+ matched peer-disabled intervention runs\.', '', text)
        text = text.replace('matched external-only controls.',
                            f"matched external-only controls. The study includes {metadata['peer_disabled_runs']:,} matched peer-disabled intervention runs.")
    readme.write_text(text, encoding='utf-8', newline='\n')
    subprocess.run([sys.executable, '-X', 'utf8', str(h.ABM/'experiments/sync_project_page.py')], check=True)


def main(args):
    root = args.peer_disabled or args.access_benchmarks or args.subsidies or args.controls
    status_path = root/'publication.json'
    save(status_path, {'state': 'waiting', 'updated_utc': now()})
    while True:
        statuses = [json.loads((folder/'status.json').read_text(encoding='utf-8'))
                    for folder in [args.controls] + ([args.subsidies] if args.subsidies else []) +
                                  ([args.access_benchmarks] if args.access_benchmarks else []) +
                                  ([args.peer_disabled] if args.peer_disabled else [])]
        status = {'state': 'failed' if any(s['state'] == 'failed' for s in statuses) else
                  'complete' if all(s['state'] == 'complete' for s in statuses) else 'running'}
        if status['state'] == 'failed':
            raise ValueError('Control run failed; dashboard data have not been replaced')
        if status['state'] == 'complete':
            break
        if not args.wait:
            raise ValueError('Controls are still running; use --wait or retry after completion')
        time.sleep(15)
    exported = root/'dashboard-export'
    save(status_path, {'state': 'validating', 'updated_utc': now()})
    command = [sys.executable, '-X', 'utf8', '-u', str(h.ABM/'experiments/analyze_interventions.py'),
                    '--source', str(args.source), '--controls', str(args.controls), '--dest', str(exported)]
    if args.subsidies:
        command.extend(['--subsidies', str(args.subsidies)])
    if args.access_benchmarks:
        command.extend(['--access-benchmarks', str(args.access_benchmarks)])
    if args.peer_disabled:
        command.extend(['--peer-disabled', str(args.peer_disabled)])
    subprocess.run(command, check=True)
    subsidy_runs = 73600 if args.subsidies else 0
    access_runs = 73600 if args.access_benchmarks else 0
    peer_disabled_runs = 715200 if args.peer_disabled else 0
    verify(args.previous, exported, subsidy_runs=subsidy_runs, access_runs=access_runs, peer_disabled_runs=peer_disabled_runs)
    # Every file is complete before exposure; metadata is replaced last.
    for path in sorted(exported.iterdir(), key=lambda p: p.name == 'metadata.json'):
        target = args.dest/path.name
        temporary = target.with_suffix(target.suffix+'.tmp')
        shutil.copy2(path, temporary)
        temporary.replace(target)
    if (args.subsidies or args.access_benchmarks or args.peer_disabled) and args.dest.resolve() == (h.ABM/'docs/results/interventions/data').resolve():
        refresh_site_counts(json.loads((exported/'metadata.json').read_text(encoding='utf-8')))
    save(status_path, {'state': 'complete', 'updated_utc': now(), 'runs': 1724800 + subsidy_runs + access_runs + peer_disabled_runs,
                       'checks': ['Original summary, graph and seed exports preserved',
                                  'All external gains paired by graph and routing',
                                  'All raw designs, demand and financial ledgers validated']})
    print('Validated matched policy results are now available in the local dashboard.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--subsidies', type=Path)
    parser.add_argument('--access-benchmarks', type=Path)
    parser.add_argument('--peer-disabled', type=Path)
    parser.add_argument('--previous', type=Path, required=True)
    parser.add_argument('--dest', type=Path, default=h.ABM/'docs/results/interventions/data')
    parser.add_argument('--wait', action='store_true')
    args = parser.parse_args()
    awake = False
    try:
        if os.name == 'nt':
            import ctypes
            awake = bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000001))
        main(args)
    except Exception as error:
        save((args.peer_disabled or args.access_benchmarks or args.subsidies or args.controls)/'publication.json', {'state': 'failed', 'updated_utc': now(), 'error': str(error)})
        raise
    finally:
        if awake:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
