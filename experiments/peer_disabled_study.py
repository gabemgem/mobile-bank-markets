"""Matched non-hub interventions without peer trading, using Peer first once."""
from pathlib import Path


def desktop_path(path):
    """Java 11 rejects the Windows extended-path prefix sometimes returned by resolve."""
    value = str(path)
    if value.startswith('\\\\?\\UNC\\'):
        value = '\\\\' + value[8:]
    elif value.startswith('\\\\?\\'):
        value = value[4:]
    return Path(value)


# Normalize only this runner and its child processes; frozen harness bytes stay intact.
if __name__ == '__main__':
    _resolve = Path.resolve
    Path.resolve = lambda self, *a, **kw: desktop_path(_resolve(self, *a, **kw))

import hashlib
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import external_controls as matched
import intervention_study as study
import run_experiments as h
from run_intervention_pool import exclusive_lock, save, now, JVM_FLAGS, counts, recent_progress, supervise

BLOCKS = {'spread', 'aggregator', 'support', 'credit', 'refill'}
RUNS = 715200


def design(spec, base, selected):
    one_rule = spec | {'rules': ['Peer first']}
    return [row | {'point_id': 'off-' + row['point_id'], 'run_id': 'off-' + row['run_id'],
                   'scenario': 'off-' + row['scenario'], 'block': 'off-' + row['block'],
                   'sharing-mode': 'No sharing', 'external-mode': 'External only',
                   'commission-subsidy-percent': 0}
            for row in study.design(one_rule, base, selected, spec['full']['seeds'], spec['full']['ticks'], full=True)
            if row['block'] in BLOCKS]


def batch(args):
    spec, base, catalog, identity = study.load(study.DEFAULT)
    family, size = args.batch.rsplit('-n', 1)
    selected = study.graphs(catalog, family, int(size), spec['full']['replicates'])
    cfg = study.config(identity, spec['full']['seeds'], spec['full']['ticks'])
    cfg['peer_disabled'] = {'routing': 'Peer first', 'blocks': sorted(BLOCKS)}
    return h.execute_design(cfg, design(spec, base, selected), [], SimpleNamespace(
        out=args.out/'full'/args.batch, resume=True, dry_run=False,
        java=args.java, javac=args.javac, netlogo_home=args.netlogo_home))


def run(args):
    out, source = args.out.resolve(), args.source.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(out/'controller.lock'):
        frozen = out/'frozen-inputs'
        if not frozen.exists():
            shutil.copytree(source/'frozen-inputs', frozen)
            for name in ['peer_disabled_study.py', 'external_controls.py', 'run_intervention_pool.py']:
                shutil.copy2(Path(__file__).with_name(name), frozen/'experiments'/name)
        hashes = {p.relative_to(frozen).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in frozen.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.class'}
        original = json.loads((source/'plan.json').read_text())
        spec, base, catalog, identity = study.load(study.DEFAULT)
        if original['fingerprint'] != identity['fingerprint']:
            raise ValueError('Current study inputs differ from the source study')
        batches = []
        for b in original['batches']:
            if b['phase'] != 'full':
                continue
            selected = study.graphs(catalog, b['generator'], b['n'], spec['full']['replicates'])
            batches.append({'batch': b['batch'], 'runs': len(design(spec, base, selected)),
                            'estimated_serial_seconds': b['n'] ** 2})
        if sum(b['runs'] for b in batches) != RUNS:
            raise ValueError('Peer-disabled plan count changed')
        old = json.loads((out/'plan.json').read_text()) if (out/'plan.json').exists() else None
        plan = {'created_utc': old['created_utc'] if old else now(), 'source': str(source),
                'original_fingerprint': identity['fingerprint'], 'input_hashes': hashes,
                'batches': batches, 'runs': RUNS, 'workers': args.workers, 'jvm_flags': JVM_FLAGS,
                'rules': ['Peer first'], 'blocks': sorted(BLOCKS),
                'reuse': 'One peer-disabled result is paired with both peer-enabled routing rules; never independent replication.'}
        if old and old != plan:
            raise ValueError('Frozen inputs or settings changed; use the original inputs or a new output directory')
        save(out/'plan.json', plan)
        (out/'logs').mkdir(exist_ok=True)
        jobs, prior = [], 0
        h.select_model('v2')
        for job in batches:
            folder = out/'full'/job['batch']
            ok, errors = counts(folder/'attempts.csv')
            if ok == job['runs'] and not errors:
                prior += ok
                continue
            log = folder/'run.log'
            jobs.append(job | {'baseline': ok, 'log_offset': log.stat().st_size if log.exists() else 0})
        env = os.environ.copy()
        env['JAVA_TOOL_OPTIONS'] = JVM_FLAGS

        def command(job):
            for name, expected in hashes.items():
                if hashlib.sha256((frozen/name).read_bytes()).hexdigest() != expected:
                    raise ValueError(f'Frozen input changed: {name}')
            return [sys.executable, '-X', 'utf8', '-u', str(frozen/'experiments/peer_disabled_study.py'),
                    'batch', '--out', str(out), '--batch', job['batch'], '--java', args.java,
                    '--javac', args.javac, '--netlogo-home', str(args.netlogo_home)]

        def verify(job):
            ok, errors = counts(out/'full'/job['batch']/'attempts.csv')
            if ok != job['runs'] or errors:
                raise ValueError(f'Incomplete or failed batch: {job["batch"]}')

        def progress(job):
            return recent_progress(out/'full'/job['batch']/'run.log', job['log_offset'], job['baseline'])

        awake = False
        try:
            if os.name == 'nt':
                import ctypes
                awake = bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000001))
            supervise(jobs, args.workers, out, command, verify, progress, env, prior_runs=prior)
        finally:
            if awake:
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        status = json.loads((out/'status.json').read_text())
        return int(status['state'] != 'complete')


if __name__ == '__main__':
    args = matched.parse_args(__doc__)
    sys.exit(run(args) if args.command == 'run' else batch(args))
