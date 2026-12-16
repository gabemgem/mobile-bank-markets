"""Matched 1,000-tick worker benchmarks; never executes the full study.

Requires psutil for sampled process-tree memory and CPU measurements.
"""
import argparse
import base64
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import statistics as stats
import subprocess
import time

import intervention_study as study
import run_experiments as h

JVM_FLAGS = ['-Xms64m', '-Xmx1024m', '-XX:ActiveProcessorCount=1']
TIMING = {'seconds', 'setup_seconds', 'simulation_seconds', 'metrics_seconds'}


def partition(rows, costs, workers):
    """Disjoint, cost-balanced shards, with reproducible mixed execution order."""
    shards, loads = [[] for _ in range(workers)], [0.0] * workers
    for row in sorted(rows, key=lambda r: (-costs[r['run_id']], r['run_id'])):
        slot = min(range(workers), key=lambda i: (loads[i], i))
        shards[slot].append(row)
        loads[slot] += costs[row['run_id']]
    for i, shard in enumerate(shards):
        random.Random(15122026 + i).shuffle(shard)
    return shards


def verify(actual, reference):
    if set(actual) != set(reference):
        raise ValueError('Missing or duplicate benchmark cases')
    for key, row in actual.items():
        if row['status'] != 'ok':
            raise ValueError(f'Failed case: {key}: {row["error"]}')
        for field, value in reference[key].items():
            if field not in TIMING and row[field] != value:
                raise ValueError(f'Non-timing outcome differs: {key}: {field}')


def schedule(durations, workers):
    loads = [0.0] * workers
    for duration in sorted(durations, reverse=True):
        slot = min(range(workers), key=loads.__getitem__)
        loads[slot] += duration
    return max(loads)


def forecast(spec, base, plan, rows, attempts, workers, overhead):
    durations, allowances = [], []
    for batch in plan['batches']:
        if batch['phase'] != 'full':
            continue
        n = batch['n']
        nearest = min(spec['timing']['sizes'], key=lambda size: abs(size - n))
        duration = allowance = 0.0
        for case in study.scenarios(spec, base, n, full=True):
            sample = [float(attempts[r['run_id']]['seconds']) for r in rows
                      if r['generator'] == batch['generator'] and r['n_nodes'] == nearest
                      and r['block'] == case['block']
                      and r['trading-rule'] == case['settings']['trading-rule']]
            scale = max(1, n / nearest)
            repeats = len(spec['full']['replicates']) * len(spec['full']['seeds'])
            mean = stats.mean(sample) * scale
            duration += repeats * mean
            allowance += repeats * max(1.5 * mean, max(sample) * scale)
        durations.append(duration + overhead)
        allowances.append(allowance + overhead)
    return {'full_runs': plan['totals']['full'], 'batches': len(durations),
            'estimated_seconds': schedule(durations, workers),
            'planning_seconds': schedule(allowances, workers),
            'scheduling': 'Longest-first whole-batch scheduling, no shared output folders'}


def run_round(root, workers, rows, costs, args, identity, reference):
    import psutil
    folder = root / f'workers-{workers}'
    saved = folder / 'summary.json'
    if saved.exists():
        result = json.loads(saved.read_text())
        if result['identity'] != identity:
            raise ValueError('Saved round has different inputs')
        return result
    if folder.exists():
        raise ValueError(f'Incomplete round: use a fresh output root, retaining diagnostics at {folder}')
    folder.mkdir()
    shards = partition(rows, costs, workers)
    handles, processes, paths = [], [], []
    peak_rss = peak_private = peak_cpu = 0
    available_min = psutil.virtual_memory().available
    baseline_cpu = psutil.cpu_percent(interval=1)
    samples = []
    start = time.perf_counter()
    last_notice = start
    try:
        for i, shard in enumerate(shards):
            output = folder / f'worker-{i:02d}'
            output.mkdir()
            paths.append(output)
            with (output / 'work.tsv').open('w', encoding='utf-8', newline='\n') as f:
                for row in shard:
                    commands = ' '.join(f'set {name} {h.netlogo_literal(row[name])}' for name in args.controls)
                    encoded = base64.b64encode(commands.encode()).decode()
                    f.write(f'{row["run_id"]}\t{row["ticks"]}\t{encoded}\n')
            log = (output / 'run.log').open('w', encoding='utf-8')
            handles.append(log)
            cmd = [args.java, *JVM_FLAGS, f'-Dnetlogo.extensions.dir={args.netlogo_home / "extensions"}',
                   '-cp', str(root / 'classes') + os.pathsep + str(args.netlogo_home / 'app/*'),
                   'BatchRunner', str(h.MODEL), str(output / 'work.tsv'),
                   str(output / 'attempts.csv'), str(output / 'engine_timing.json'), '4', '100,200,1000']
            processes.append(subprocess.Popen(cmd, cwd=h.ABM, stdout=log, stderr=subprocess.STDOUT))
        while any(p.poll() is None for p in processes):
            rss = private = 0
            for process in processes:
                try:
                    for item in [psutil.Process(process.pid), *psutil.Process(process.pid).children(recursive=True)]:
                        memory = item.memory_info()
                        rss += memory.rss
                        private += getattr(memory, 'private', memory.rss)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            cpu = psutil.cpu_percent(interval=None)
            peak_cpu = max(peak_cpu, cpu)
            peak_rss, peak_private = max(peak_rss, rss), max(peak_private, private)
            available_min = min(available_min, psutil.virtual_memory().available)
            samples.append({'elapsed_seconds': time.perf_counter() - start, 'cpu_percent': cpu,
                            'rss_bytes': rss, 'private_bytes': private,
                            'available_bytes': psutil.virtual_memory().available})
            if time.perf_counter() - last_notice >= 30:
                done = sum(len(h.read_attempts(p / 'attempts.csv')) for p in paths if (p / 'attempts.csv').exists())
                print(f'{workers} workers: {done}/{len(rows)} completed; RSS {rss / 2**30:.2f} GiB; system CPU {cpu:.0f}%', flush=True)
                last_notice = time.perf_counter()
            if any(p.poll() not in (None, 0) for p in processes):
                raise RuntimeError(f'Worker failed; inspect logs in {folder}')
            time.sleep(2)
        wall = time.perf_counter() - start
        actual = {}
        for output in paths:
            shard_attempts = h.read_attempts(output / 'attempts.csv')
            if actual.keys() & shard_attempts.keys():
                raise ValueError('Duplicate cases across shards')
            actual.update(shard_attempts)
        verify(actual, reference)
        # Compare each checkpoint too; observations must not change model dynamics.
        observed = {}
        for output in paths:
            with (output / 'trajectories.csv').open(newline='') as f:
                for row in csv.DictReader(f):
                    key = (row['run_id'], row['tick'])
                    if key in observed:
                        raise ValueError('Duplicate trajectory checkpoint')
                    observed[key] = row
        expected = {}
        with (args.serial / 'trajectories.csv').open(newline='') as f:
            for row in csv.DictReader(f):
                if row['run_id'] in reference:
                    expected[row['run_id'], row['tick']] = row
        if observed != expected:
            raise ValueError('Trajectory outcomes differ from serial reference')
        h.write_csv(folder / 'resources.csv', samples)
        h.write_csv(folder / 'attempts.csv', actual.values())
        overheads = []
        for output in paths:
            timing = json.loads((output / 'engine_timing.json').read_text())
            shard_attempts = h.read_attempts(output / 'attempts.csv')
            overheads.append(max(0, timing['engine_seconds'] - sum(float(r['seconds']) for r in shard_attempts.values())))
        spec, base, _, _ = study.load(study.DEFAULT)
        plan = json.loads((args.plan / 'plan.json').read_text())
        result = {'identity': identity, 'workers': workers, 'successful_runs': len(actual),
                  'wall_seconds': wall, 'runs_per_second': len(rows) / wall,
                  'mean_run_seconds': stats.mean(float(r['seconds']) for r in actual.values()),
                  'peak_rss_gib': peak_rss / 2**30, 'peak_private_gib': peak_private / 2**30,
                  'minimum_available_gib': available_min / 2**30,
                  'baseline_system_cpu_percent': baseline_cpu,
                  'mean_system_cpu_percent': stats.mean(r['cpu_percent'] for r in samples),
                  'peak_system_cpu_percent': peak_cpu, 'all_outcomes_match_serial': True,
                  'forecast': forecast(spec, base, plan, rows, actual, workers, stats.mean(overheads))}
        saved.write_text(json.dumps(result, indent=2))
        print(json.dumps({k: v for k, v in result.items() if k != 'identity'}), flush=True)
        return result
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            process.wait()
        for log in handles:
            log.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--serial', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--workers', type=int, nargs='+', default=[2, 4, 8, 1])
    parser.add_argument('--java', required=True)
    parser.add_argument('--javac', required=True)
    parser.add_argument('--netlogo-home', type=Path, default=Path('C:/Program Files/NetLogo 7.0.3'))
    args = parser.parse_args()
    if len(set(args.workers)) != len(args.workers) or any(n < 1 or n > 16 for n in args.workers):
        raise ValueError('Use distinct worker counts between 1 and 16')
    args.out = args.out.resolve()
    spec, base, catalog, model_identity = study.load(study.DEFAULT)
    plan = json.loads((args.plan / 'plan.json').read_text())
    manifest = json.loads((args.serial / 'manifest.json').read_text())
    if plan['fingerprint'] != model_identity['fingerprint'] or manifest['config']['intervention_identity'] != model_identity:
        raise ValueError('Plan/serial reference differ from current inputs')
    rows = [r for r in study.timing_design(spec, base, catalog) if r['ticks'] == 1000]
    reference = {k: v for k, v in h.read_attempts(args.serial / 'attempts.csv').items() if k in {r['run_id'] for r in rows}}
    if len(reference) != len(rows) or any(r['status'] != 'ok' for r in reference.values()):
        raise ValueError('Complete successful serial reference required')
    costs = {key: float(row['seconds']) for key, row in reference.items()}
    identity = {'model': model_identity, 'jvm_flags': JVM_FLAGS, 'warmups_per_worker': 4,
                'logical_processors': os.cpu_count(), 'cases': len(rows),
                'benchmark_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    args.out.mkdir(parents=True, exist_ok=True)
    h.select_model('v2')
    args.controls, _ = h.controls()
    build = args.out / 'classes'
    build.mkdir(exist_ok=True)
    subprocess.run([args.javac, '-cp', str(args.netlogo_home / 'app/*'), '-d', str(build),
                    str(h.ABM / 'experiments/BatchRunner.java')], check=True)
    results = [run_round(args.out, n, rows, costs, args, identity, reference) for n in args.workers]
    (args.out / 'summary.json').write_text(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
