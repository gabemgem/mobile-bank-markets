# Parallel intervention-study benchmark

The benchmark executes only the saved timing cases, never the full study.
The machine reports 8 physical cores, 16 logical processors and 64 GB RAM.
Logical processors share physical-core resources; worker count is selected from
measured throughput rather than the processor count alone.

## Design

Each worker-count test executes the same 1,264 cases at 1,000 ticks: both
synthetic generators, sparse/dense endpoint graphs, sizes 2/12/24, two seeds and
all pilot intervention/routing cases plus the refill stress case. Whole-study
refill interactions are not exhaustively benchmarked. Four additional warm-up
runs per JVM are discarded from model results, but startup and warm-ups remain
in the elapsed-time comparison.

Cases are assigned to disjoint cost-balanced shards using previous serial
timings, then shuffled reproducibly within each shard. Separate Java processes
write separate folders. Every final outcome and every 100/200/1,000-tick
checkpoint must match the existing serial results exactly; timing fields are
excluded from that comparison.

All worker counts, including a fresh single-worker control, use Java 11,
NetLogo 7.0.3 and these per-JVM settings:

```text
-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1
```

The processor setting limits JVM background-thread ergonomics; it does not pin a
process to a specific core. Use these same settings for a full run based on the
resulting estimates. Memory and total system CPU are sampled every two seconds
with `psutil`; sampled peaks can miss brief spikes. System CPU includes other
applications. These are active-device benchmarks, not isolated laboratory tests.

## Reproduce

Use the existing prepared plan and matching serial timing inputs. Install
`psutil` in the Python environment if needed. Supply explicit Java/Javac paths
when they are not on the executable search path:

```powershell
python experiments/parallel_benchmark.py --out results/v2-parallel-benchmark-2026-12-15 --serial results/v2-interventions-timing-2026-12-15 --plan results/v2-interventions-2026-12-15-final --workers 2 4 8 1 --java java --javac javac
```

Completed rounds can be reused with identical input hashes. An interrupted
round requires a fresh output root; its existing diagnostics are retained.
Raw attempts, resource samples and trajectories remain under ignored `results/`.

## Runtime interpretation

The forecast reweights concurrent per-case times to the 1,688,000-run design,
matching generator, mechanism and trading rule at the nearest measured size.
Larger unmeasured sizes scale upward. It schedules the 46 full batches longest
first into the selected number of worker slots, including the final uneven
batch tail and measured engine overhead. The planning allowance uses at least
1.5 times mean case time and the slowest relevant case in each block; it is not
a statistical confidence interval.

The estimates assume the same JVM settings, model/output settings and similar
background load. They do not establish sustained multi-day thermal behavior or
cover sleep, interruptions, cloud-sync delays or changed machine load. Before a
full run, keep model/config/network inputs fixed and never let two workers write
the same batch folder. No full-study batch is started by this benchmark.

## Measured parallel results

| Workers | Elapsed time for 1,264 cases | Runs/second | Peak sampled worker RAM | Mean system CPU | Full-study estimate | Planning allowance |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 466 seconds | 2.71 | 0.28 GiB | 41% | 8.4 days | 12.6 days |
| 2 | 254 seconds | 4.97 | 0.54 GiB | 48% | 4.5 days | 6.8 days |
| 4 | 166 seconds | 7.63 | 1.05 GiB | 64% | 2.7 days | 4.2 days |
| 8 | 127 seconds | 9.98 | 2.07 GiB | 90% | 2.1 days | 3.4 days |

All 5,056 measured cases and their 15,168 checkpoints matched the original serial
results exactly. The four tests also executed 60 discarded warm-up runs in total.
Eight workers delivered 3.7 times the measured throughput of the fresh
single-worker control and 31% more throughput than four, reducing the weighted
expected full-study duration versus four by about 15 hours. They used little of
the available RAM but most of the available CPU capacity. The tests ran in
2/4/8/1 order, once per worker count, while other applications remained active.
The new single-worker estimate uses the explicit JVM flags above; the earlier
serial estimate used the JVM defaults.

Detailed results are saved in
`results/v2-parallel-benchmark-2026-12-15/summary.json`, with per-round attempts,
trajectories and CPU/memory samples in its worker-count subfolders. These are
benchmark outputs, separate from the full-study batch outputs.

Use **8 workers for a dedicated run**. Use **4 workers while actively using the
device** if responsiveness matters more than the shorter runtime. Sixteen
logical processors do not represent sixteen independent cores: this device has
eight physical cores, and both background applications and JVM threads compete
for those resources. Eight is the fastest tested count; sixteen workers have
not been benchmarked.

## Supervised full-study execution

`run_intervention_pool.py` provides a bounded eight-worker queue. It freezes the
model, required scripts/configs, public synthetic CSVs and Fetch extension under
the study output folder. No survey files are copied. It records the committed
revision and input hashes. Repository edits then have no effect on the frozen
study, and the supervisor verifies the snapshot before starting each batch.

From `ABM/`, after committing the source, prepare once and run the frozen copy:

```powershell
python experiments/run_intervention_pool.py prepare --out results/v2-interventions-2026-12-15-final --revision <committed-revision>
python results/v2-interventions-2026-12-15-final/frozen-inputs/experiments/run_intervention_pool.py run --out results/v2-interventions-2026-12-15-final --workers 8 --java java --javac javac
```

Supply the installed Java/Javac paths when necessary. The supervisor supplies
`JAVA_TOOL_OPTIONS=-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1` to its child
processes. It dispatches the estimated longest batches first, replenishing slots
until all 46 batches finish. Each batch uses the existing fingerprint-checked
`--resume` mechanism and its own output directory. No seed or experiment setting
changes. On Windows the supervisor requests that the system remain awake while
it runs, and releases that request on exit.

For detached Windows execution, launch the frozen supervisor with
`Start-Process -WindowStyle Hidden`, redirecting stdout/stderr to files under
`supervisor/`. The process continues after the launching terminal exits.

Inspect these files under the study folder:

- `supervisor/snapshot.json`: committed revision, frozen input hashes and queue.
- `supervisor/launch.json`: supervisor PID, worker count and JVM settings.
- `supervisor/status.json`: atomically updated progress, active batch PIDs and errors.
- `supervisor/logs/<batch>.log`: per-batch launcher output.
- `full/<batch>/run.log`, `attempts.csv`, `trajectories.csv`: model progress/checkpoints.

To watch progress from a PowerShell terminal in `ABM/`:

```powershell
Get-Content results/v2-interventions-2026-12-15-final/supervisor/stdout.log -Tail 10 -Wait
```

The supervisor prints a progress heartbeat every 30 seconds. Press Ctrl+C to
stop viewing the log; that does not stop the detached study. For a one-time
structured status check:

```powershell
Get-Content results/v2-interventions-2026-12-15-final/supervisor/status.json -Raw | ConvertFrom-Json | Select-Object state,successful_runs,total_runs,errors,updated_utc
```

Check `updated_utc` as well as `state`: an old status file does not prove a process
is still running. Temporary Windows file-sharing locks are retried; if a status
refresh remains unavailable, the supervisor logs a warning and continues model
runs. The stdout heartbeat provides an independent progress view.

A simulation error or failed batch stops dispatch and terminates the active
process trees, retaining per-run checkpoints. An exclusive OS lock prevents two
supervisors from writing to the same study. To stop voluntarily, create the file
`supervisor/STOP`; to resume, remove it and rerun the same frozen supervisor
command. Completed batches are verified/skipped and partial batches resume.

Tests exercise disjoint bounded dispatch, longest-first ordering, checkpoint
progress on resume, fail-fast cleanup and the exclusive supervisor lock. The
original v1 file is checked against its preserved SHA-256 before snapshotting.
