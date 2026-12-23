"""Run matched external-only controls without changing the original intervention study."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import intervention_study as study
import run_experiments as h
from run_intervention_pool import exclusive_lock, save, now, JVM_FLAGS


def design(spec, base, selected):
    """Match both routing labels, all graph/seed pairs and the original horizon."""
    n = int(selected[0]['n_nodes'])
    rows = []
    for rule in spec['rules']:
        suffix = 'peer' if rule == 'Peer first' else 'timed'
        cfg = {'model_version': 'v2', 'mode': 'grid', 'ticks': spec['full']['ticks'],
               'seeds': spec['full']['seeds'], 'parameters': {'selected-market': [selected[0]['network_id']]},
               'base': base | {'sharing-mode': 'No sharing', 'external-mode': 'External only',
                                'trading-rule': rule, 'requests-per-tick': 2*n}}
        prototypes, rejected = h.build_design(cfg)
        if rejected:
            raise ValueError('Invalid external-only control')
        for index, graph in enumerate(selected):
            point = f'external-{suffix}-g{index:02d}'
            for prototype in prototypes:
                rows.append(prototype | {'point_id': point,
                    'run_id': f"{point}-s{prototype['model-seed']}",
                    'selected-market': graph['network_id'], 'scenario': f'external-{suffix}',
                    'block': 'external', 'generator': graph['generator'], 'n_nodes': n,
                    'fit_id': graph['fit_id']})
    return rows


def batch(args):
    spec, base, catalog, identity = study.load(study.DEFAULT)
    family, size = args.batch.rsplit('-n', 1)
    selected = study.graphs(catalog, family, int(size), spec['full']['replicates'])
    cfg = study.config(identity, spec['full']['seeds'], spec['full']['ticks'])
    cfg['matched_external_only'] = True
    return h.execute_design(cfg, design(spec, base, selected), [], SimpleNamespace(
        out=args.out/'full'/args.batch, resume=True, dry_run=False,
        java=args.java, javac=args.javac, netlogo_home=args.netlogo_home))


def run(args, *, script_name='external_controls.py', runs=36800, wait_for=None):
    source = args.source.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(out/'controller.lock'):
        frozen = out/'frozen-inputs'
        if not frozen.exists():
            shutil.copytree(source/'frozen-inputs', frozen)
            for name in dict.fromkeys(['external_controls.py', 'run_intervention_pool.py', script_name]):
                shutil.copy2(Path(__file__).with_name(name), frozen/'experiments'/name)
        # Refuse to mix snapshots, including the controller and public network library.
        hashes = {p.relative_to(frozen).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in frozen.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.class'}
        old = json.loads((out/'plan.json').read_text()) if (out/'plan.json').exists() else None
        original = json.loads((source/'plan.json').read_text())
        batches = [b['batch'] for b in original['batches'] if b['phase'] == 'full']
        plan = {'created_utc': old['created_utc'] if old else now(), 'source': str(source),
                'original_fingerprint': original['fingerprint'], 'input_hashes': hashes,
                'batches': batches, 'runs': runs, 'workers': args.workers,
                'jvm_flags': JVM_FLAGS, 'rules': original['spec']['rules']}
        if wait_for is not None:
            plan['wait_for'] = str(wait_for.resolve())
        if old and old != plan:
            raise ValueError('Control snapshot or run settings changed; use a new output directory')
        save(out/'plan.json', plan)
        env = os.environ.copy()
        env['JAVA_TOOL_OPTIONS'] = JVM_FLAGS
        status = {'state': 'running', 'started_utc': now(), 'completed_batches': [], 'failed_batches': [],
                  'total_batches': len(batches), 'planned_runs': plan['runs']}
        save(out/'status.json', status)
        if wait_for is not None:
            status['state'] = 'queued'
            status['queued_utc'] = now()
            status['waiting_for'] = str(wait_for.resolve())
            save(out/'status.json', status)
            while True:
                prior = json.loads(wait_for.read_text(encoding='utf-8'))
                if prior['state'] in ['complete', 'failed']:
                    break
                time.sleep(15)
            status['state'] = 'running'
            status['started_utc'] = now()
            save(out/'status.json', status)
        def execute(name):
            command = [sys.executable, '-u', str(frozen/'experiments'/script_name),
                       'batch', '--out', str(out), '--batch', name, '--java', args.java,
                       '--javac', args.javac, '--netlogo-home', str(args.netlogo_home)]
            with (out/f'{name}.log').open('a', encoding='utf-8') as log:
                return subprocess.run(command, cwd=frozen, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(execute, name): name for name in batches}
            for future in as_completed(jobs):
                name, code = jobs[future], future.result()
                status['failed_batches' if code else 'completed_batches'].append(name)
                status['updated_utc'] = now()
                save(out/'status.json', status)
                print(f"{name}: exit {code}; {len(status['completed_batches'])}/{len(batches)} complete", flush=True)
        status['state'] = 'failed' if status['failed_batches'] else 'complete'
        status['finished_utc'] = now()
        save(out/'status.json', status)
        return int(bool(status['failed_batches']))


def parse_args(description=__doc__):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('command', choices=['run', 'batch'])
    parser.add_argument('--source', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--batch')
    parser.add_argument('--wait-for', type=Path)
    parser.add_argument('--workers', type=int, default=8, choices=range(1, 9))
    parser.add_argument('--java', default='C:/Program Files/Eclipse Adoptium/jdk-11.0.18.10-hotspot/bin/java.exe')
    parser.add_argument('--javac', default='C:/Program Files/Eclipse Adoptium/jdk-11.0.18.10-hotspot/bin/javac.exe')
    parser.add_argument('--netlogo-home', type=Path, default=Path('C:/Program Files/NetLogo 7.0.3'))
    return parser.parse_args()


if __name__ == '__main__':
    args = parse_args()
    sys.exit(run(args) if args.command == 'run' else batch(args))
