"""Freeze inputs and supervise resumable full-study batches in separate processes."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import intervention_study as study
import run_experiments as h

JVM_FLAGS = '-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1'
V1_SHA256 = '105129cf36d2ff9fa4aeaab961b3f581586860cf30bcffe7a3474b11a1be70da'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    payload = json.dumps(value, indent=2) + '\n'
    for attempt in range(6):
        try:
            temporary.write_text(payload, encoding='utf-8')
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(min(0.1 * 2 ** attempt, 1))


@contextmanager
def exclusive_lock(path):
    with path.open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            if os.name == 'nt':
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def prepare(out, revision):
    _, _, _, identity = study.load(study.DEFAULT)
    plan_path = out / 'plan.json'
    plan = json.loads(plan_path.read_text())
    if plan['fingerprint'] != identity['fingerprint']:
        raise ValueError('Plan differs from current model inputs')
    if digest(h.ABM / 'MobileBankMarkets_v1.nlogox') != V1_SHA256:
        raise ValueError('V1 differs from its preserved hash')
    control = out / 'supervisor'
    control.mkdir(exist_ok=True)
    with exclusive_lock(control / 'supervisor.lock'):
        snapshot = out / 'frozen-inputs'
        if snapshot.exists() or (control / 'snapshot.json').exists():
            raise ValueError('Snapshot already exists; verify/use it with run rather than overwriting')
        files = list(identity['sha256']) + [
            'MobileBankMarkets_v1.nlogox', 'experiments/policy_study.py',
            'experiments/run_intervention_pool.py', 'fetch/fetch.jar']
        sources = {name: h.ABM / name for name in files}
        if any(not path.is_file() for path in sources.values()):
            raise ValueError('Required snapshot input missing')
        hashes = {name: digest(path) for name, path in sources.items()}
        for name, source in sources.items():
            target = snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        timings = json.loads((out / 'runtime-estimates.json').read_text())
        costs = {row['batch']: row['estimated_seconds'] for row in timings['batches'] if row['phase'] == 'full'}
        batches = [row | {'estimated_serial_seconds': costs[row['batch']]} for row in plan['batches'] if row['phase'] == 'full']
        save(control / 'snapshot.json', {'created_utc': now(), 'revision': revision,
             'fingerprint': identity['fingerprint'], 'input_hashes': hashes,
             'plan_sha256': digest(plan_path), 'snapshot': str(snapshot),
             'jvm_flags': JVM_FLAGS, 'batches': batches, 'total_runs': plan['totals']['full']})
    print(f'Frozen {len(files)} inputs for {plan["totals"]["full"]:,} runs at {snapshot}', flush=True)


def validate_snapshot(out):
    manifest = json.loads((out / 'supervisor/snapshot.json').read_text())
    snapshot = Path(manifest['snapshot'])
    if h.ABM.resolve() != snapshot.resolve():
        raise ValueError('Run the supervisor from frozen-inputs/experiments/run_intervention_pool.py')
    for name, expected in manifest['input_hashes'].items():
        if digest(snapshot / name) != expected:
            raise ValueError(f'Frozen input changed: {name}')
    if digest(out / 'plan.json') != manifest['plan_sha256']:
        raise ValueError('Saved plan changed')
    _, _, _, identity = study.load(study.DEFAULT)
    if identity['fingerprint'] != manifest['fingerprint']:
        raise ValueError('Frozen identity differs from prepared study')
    return manifest


def counts(path):
    attempts = h.read_attempts(path)
    return sum(r['status'] == 'ok' for r in attempts.values()), sum(r['status'] != 'ok' for r in attempts.values())


def recent_progress(path, offset, baseline):
    if not path.exists():
        return baseline, 0
    with path.open('rb') as handle:
        handle.seek(max(offset, path.stat().st_size - 8192))
        tail = handle.read().decode('utf-8', errors='replace')
    matches = re.findall(r'Finished (\d+)/(\d+); errors=(\d+)', tail)
    if not matches:
        return baseline, 0
    completed, _, errors = map(int, matches[-1])
    return baseline + completed - errors, errors


def terminate_tree(process):
    import psutil
    try:
        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
    except psutil.NoSuchProcess:
        return
    for item in children + [parent]:
        try:
            item.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(children + [parent], timeout=10)
    for item in alive:
        try:
            item.kill()
        except psutil.NoSuchProcess:
            pass
    process.wait()


def supervise(jobs, workers, control, command, verify, progress, env=None, poll_seconds=2, prior_runs=0):
    """Bound concurrency, stop on failure, and retain per-job diagnostics/checkpoints."""
    queue = sorted(jobs, key=lambda job: (-job['estimated_serial_seconds'], job['batch']))
    active = {}
    state = {'pid': os.getpid(), 'started_utc': now(), 'state': 'running', 'previously_completed_runs': prior_runs,
             'total_runs': prior_runs + sum(job['runs'] for job in jobs),
             'workers': workers, 'jobs': {job['batch']: job | {'state': 'queued', 'successful_runs': job.get('baseline', 0), 'errors': 0} for job in jobs}}
    last_heartbeat = last_warning = 0.0
    def publish():
        nonlocal last_heartbeat, last_warning
        state['updated_utc'] = now()
        state['successful_runs'] = prior_runs + sum(j['successful_runs'] for j in state['jobs'].values())
        state['errors'] = sum(j['errors'] for j in state['jobs'].values())
        stamp = time.monotonic()
        if stamp - last_heartbeat >= 30 or state['state'] != 'running':
            print(f'{now()} Progress: {state["successful_runs"]:,}/{state["total_runs"]:,}; '
                  f'active={len(active)}; errors={state["errors"]}; state={state["state"]}', flush=True)
            last_heartbeat = stamp
        try:
            save(control / 'status.json', state)
        except OSError as exc:
            # Progress reporting is optional; model checkpoints remain authoritative.
            if stamp - last_warning >= 30:
                print(f'{now()} Could not refresh status.json; continuing simulations: {exc}', file=sys.stderr, flush=True)
                last_warning = stamp
    try:
        while queue or active:
            if (control / 'STOP').exists():
                state['state'] = 'stopped'
                break
            while queue and len(active) < workers:
                job = queue.pop(0)
                name = job['batch']
                log = (control / 'logs' / f'{name}.log').open('a', encoding='utf-8')
                try:
                    process = subprocess.Popen(command(job), cwd=h.ABM, env=env, stdout=log,
                        stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                except BaseException:
                    log.close()
                    raise
                active[name] = process, log, job
                state['jobs'][name].update(state='running', pid=process.pid, started_utc=now())
                print(f'{now()} Started {name}, PID {process.pid}, {job["runs"]:,} planned runs', flush=True)
            for name, (process, log, job) in list(active.items()):
                completed, errors = progress(job)
                state['jobs'][name].update(successful_runs=completed, errors=errors)
                code = process.poll()
                if code is None:
                    if errors:
                        raise RuntimeError(f'{name} reported simulation errors; stopping pool')
                    continue
                log.close()
                del active[name]
                if code != 0:
                    state['jobs'][name].update(state='failed', exit_code=code)
                    raise RuntimeError(f'{name} exited with code {code}')
                try:
                    verify(job)
                except BaseException:
                    state['jobs'][name]['state'] = 'failed'
                    raise
                state['jobs'][name].update(state='complete', successful_runs=job['runs'], errors=0, finished_utc=now())
                print(f'{now()} Completed {name}', flush=True)
            publish()
            if active:
                time.sleep(poll_seconds)
        else:
            state['state'] = 'complete'
    except BaseException as exc:
        state['state'] = 'failed'
        state['error'] = str(exc)
        raise
    finally:
        for name, (process, log, job) in active.items():
            terminate_tree(process)
            log.close()
            state['jobs'][name]['state'] = 'interrupted'
        publish()
    return state


def run(args):
    out = args.out.resolve()
    control = out / 'supervisor'
    with exclusive_lock(control / 'supervisor.lock'):
        manifest = validate_snapshot(out)
        h.select_model('v2')
        jobs, finished = [], []
        for batch in manifest['batches']:
            folder = out / 'full' / batch['batch']
            ok, errors = counts(folder / 'attempts.csv')
            if ok == batch['runs'] and not errors:
                saved = json.loads((folder / 'config.json').read_text())
                if saved['intervention_identity']['fingerprint'] != manifest['fingerprint']:
                    raise ValueError('Existing completed batch has different inputs')
                finished.append(batch['batch'])
                continue
            logfile = folder / 'run.log'
            jobs.append(batch | {'baseline': ok, 'log_offset': logfile.stat().st_size if logfile.exists() else 0})
        save(control / 'launch.json', {'started_utc': now(), 'pid': os.getpid(), 'revision': manifest['revision'],
             'workers': args.workers, 'jvm_flags': JVM_FLAGS, 'total_runs': manifest['total_runs'],
             'previously_completed_batches': finished, 'pending_batches': len(jobs), 'snapshot': manifest['snapshot']})
        (control / 'logs').mkdir(exist_ok=True)
        environment = os.environ.copy()
        environment['JAVA_TOOL_OPTIONS'] = JVM_FLAGS
        def command(job):
            validate_snapshot(out)
            return [sys.executable, '-u', str(h.ABM / 'experiments/intervention_study.py'),
                    'full', '--out', str(out), '--batch', job['batch'], '--resume',
                    '--java', args.java, '--javac', args.javac, '--netlogo-home', str(args.netlogo_home)]
        def verify(job):
            ok, errors = counts(out / 'full' / job['batch'] / 'attempts.csv')
            if ok != job['runs'] or errors:
                raise ValueError(f'Incomplete or failed output for {job["batch"]}')
        def progress(job):
            return recent_progress(out / 'full' / job['batch'] / 'run.log', job['log_offset'], job['baseline'])
        sleep_request = False
        if os.name == 'nt':
            import ctypes
            sleep_request = bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000001))
        print(f'{now()} Running {len(jobs)} pending batches with {args.workers} workers; idle-sleep prevention={sleep_request}', flush=True)
        try:
            prior_runs = sum(b['runs'] for b in manifest['batches'] if b['batch'] in finished)
            supervise(jobs, args.workers, control, command, verify, progress, environment, prior_runs=prior_runs)
        finally:
            if sleep_request:
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'run'])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--revision')
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--java', default='java')
    parser.add_argument('--javac', default='javac')
    parser.add_argument('--netlogo-home', type=Path, default=Path('C:/Program Files/NetLogo 7.0.3'))
    args = parser.parse_args()
    if not 1 <= args.workers <= 8:
        raise ValueError('Use 1–8 workers, the benchmarked range')
    if args.action == 'prepare':
        if not args.revision:
            raise ValueError('Record the committed --revision when freezing inputs')
        prepare(args.out.resolve(), args.revision)
    else:
        run(args)


if __name__ == '__main__':
    main()
