# Company-funded intervention experiments

The specification is `configs/v2-interventions.json`; the model's Info tab gives
the same mechanisms. V1 is preserved byte-for-byte. Disabling the intervention
controls reproduces the previous v2 trajectories in regression tests.

## Shared comparison conditions

Keep original operators, ties, spring positions, customer profiles and original
requests fixed for each graph/seed. No universal hub node is added. Assign
interventions after layout/profile initialization, using separate seeded streams.
Coverage is nested as its requested level increases.

The dashboard defaults to matched external-only rebalancing as its reference.
The original sharing reference remains selectable: network sharing with external
fallback, uniform 1% commissions and no fee subsidy. Outside access is 50%, travel/service is 3+1 ticks, opening is
8/12 ticks and the per-swap limit is 500. No new outside-provider inventory,
capacity, queue or access experiments are included. Market demand is two requests
per kiosk per tick, with the existing heterogeneity. Starting cash/e-float is 500
each; trigger/target/reserve is 25%/50%/100.

Companies fund interventions without additional operator/customer charges.
Existing peer commissions remain unchanged whenever sharing is enabled. Record resources
and effort separately; their different units cannot be summed into a monetary
cost-effectiveness score without prices.

## Exact mechanisms

| Intervention | Behavior and comparable resources |
| --- | --- |
| Tenfold cash hub | Select one existing highest-degree, random or lowest-degree kiosk, including isolates and random degree ties. Start it with 5,000 cash and 5,000 e-float. Customers, ties, participation, trips and trade limits stay unchanged. Record its degree and traffic weight. |
| Spread-capital control | Distribute the same extra 4,500 cash and 4,500 e-float equally across all original kiosks. No designated hub. Total initial resources exactly match Tenfold; per-kiosk additions vary with size. |
| Unlimited cash hub | Company-backed cash/e-float via exact recorded top-ups rather than a large numerical approximation. It does not initiate refill trips. Requester budgets, ties and normal one-pending/one-booking-per-tick throughput still bind. No finite matched spread control. |
| Aggregator service | A seeded subset receives instantaneous company grants maintaining free cash/float at least at the ordinary starting balance and funding larger customer requests. Covered kiosks do not initiate refill trips, but can supply ordinary peers. Record actual clients, asset injections and refill events. This is an ideal guarantee with enough capacity, not an explicit aggregator node/fleet/queue. |
| Shop-open support | A seeded percentage stays open during trips, with the same settlement delays and reservations. Record actual supported kiosks, support kiosk-ticks, supported trips and travelling-while-open ticks. Enough company staffing/delivery capacity for those kiosks is assumed. |
| Time-aware trading | Consider feasible allowed peers and open accessible outside service together. Prefer full-target offers; then shortest completion time, largest net refill, lowest requester-paid fee, random ties. If no full offer exists, use the same ranking among partial offers. No booking against future opening or anticipated partner availability. |
| Float credit | Ordinary kiosks receive a capped revolving e-float line. Draw toward the target before rebalancing or to fund an otherwise unaffordable deposit. Repay from free surplus float above target and reserve. Every draw adds equal assets and liabilities. No cash credit, interest, deadline, default or fee. Record draws, repayments, outstanding/peak debt, eligible line capacity and end-of-tick debt exposure in float-unit ticks. |

Aggregator counts are capped at population; support percentages round to whole
kiosks, so very small markets can have duplicate realized coverage. Experiments
omit aggregator counts above population and explicitly include full coverage.
Only the unlimited hub has unbounded peer offers; aggregator clients supply peers
under ordinary free-balance constraints, permitting indirect spillovers.

Refill-event counts refer to positive asset top-ups, not physical courier trips.
Low-balance percentages still describe booked asset ratios: a guaranteed kiosk
can appear low relative to its accumulated holdings while every customer request
remains fundable by its company backstop.

Guarantees are not resource-matched to finite capital: report actual funding as
well as coverage. Company-backed kiosks do not draw the separate credit line.
Overlapping guarantees attribute grants to the unlimited hub first, avoiding
double counting. Terminal unpaid credit is a liability, not a grant. Intervention
blocks are studied separately; combined settings are accounting tests.

## Proposed ranges

Each scenario is crossed with both trading rules. Pilot refill changes are OAT;
the full design crosses all three refill controls jointly. Other intervention
blocks are not all crossed with each other.

| Dimension | Settings |
| --- | --- |
| Cash hubs | Tenfold / Unlimited × highest / random / lowest degree; finite spread control |
| Aggregator clients | 1, 2, 4, 8, 16, 24 where feasible, plus the whole population |
| Shop-open coverage | 0%, 25%, 50%, 75%, 100% |
| Float line per ordinary kiosk | 0, 250, 500, 1,000 |
| Refill trigger | 15%, 25%, 35% |
| Refill target | 40%, 50%, 60% |
| Outgoing reserve | 0, 100, 200 |

The **1,872-run pilot** uses sizes 8/16/24, two graphs per size/family, three seeds
and 200 ticks, covering both public synthetic mutual-willingness generators.
The optional **1,688,000-run full matrix** uses all 920 graphs, 20 seeds, 1,000
ticks and the joint refill grid, in family/size batches below 50,000 runs. The
pilot can screen mechanisms before committing to that full budget.

Timing covers sizes 2/12/24, sparse/dense endpoint graphs per family/size, two
seeds, all pilot mechanism/routing cases, an extra refill stress combination and
200/1,000-tick horizons: **2,528 measured runs** plus two discarded warm-ups.
Seeded shuffled order spreads JIT effects across cases. New burden metrics and
trajectory output are timed too. Do not run concurrent simulation batches while timing.

On 15 December 2026, all 2,528 benchmark runs passed in 590 seconds on the
development machine. They imply about 5.5 minutes for the pilot (8.1 minutes
planning allowance) and 7.7 days for the optional full matrix (11.8 days planning
allowance), run serially. These are workload-specific estimates, not guarantees.
Full execution is a separate explicit step; use the pilot to review the design first.

The 1,872-run pilot also completed without errors, using about 299 seconds of
compilation/engine time. Paired demand, asset ledgers, credit liabilities and the
full aggregator guarantee passed the summary checks. Equal-weighted across its
36 graph/seed pairs, requested value served was 43.49% for the peer-first
reference and 46.21% for time-aware routing alone. Under peer-first routing,
the matched spread-capital control served 47.55%, versus 44.43–45.18% for finite
cash-hub placements; full shop-open support served 54.52%. These are short-horizon
screening results, not calibrated predictions or cost-effectiveness rankings.
Prioritize service continuity, distributed capital and routing in a narrower
longer-horizon study; retain refill interactions and placement sensitivity.

## Run and inspect

From `ABM/`, use Python 3.10+, Java 11 and NetLogo 7.0.3. Add `--java` and `--javac`
with full paths if necessary. Fetch installation remains
`python scripts/install_netlogo_fetch.py`.

```powershell
python -m unittest discover -s experiments -p 'test_*.py'
python experiments/intervention_study.py prepare --out results/v2-interventions-2026-12-15-final
python experiments/intervention_study.py benchmark --out results/v2-interventions-2026-12-15-final --timing-out results/v2-interventions-timing-2026-12-15
python experiments/intervention_study.py estimate --out results/v2-interventions-2026-12-15-final --timing-out results/v2-interventions-timing-2026-12-15
python experiments/intervention_study.py pilot --out results/v2-interventions-2026-12-15-final
python experiments/intervention_study.py summarize --out results/v2-interventions-2026-12-15-final
```

Use new output folders for changed inputs; `--resume` continues identical runs.
Model, runner, configs and network CSVs are fingerprinted. Preparation executes no
simulation. Full execution requires an explicit batch; for example:

```powershell
python experiments/intervention_study.py full --out results/v2-interventions-2026-12-15-final --batch pooled-n12 --dry-run
```

Inspect the budget and pilot before executing a saved full batch with `--resume`.
The estimator matches family, block and rule at the exact measured horizon, using
nearest size with upward scaling. Means pool settings within each block; planning
uses at least 1.5 times the mean and the slowest relevant run. This is a coarse
machine-specific budget, not a confidence bound. Full refill combinations are
bracketed by OAT cases and a stress case, not exhaustively timed.

### Parallel execution

Different saved full batches can run concurrently in separate Python/Java
processes. Each batch owns its own output folder, compiled classes, logs and
checkpoints. For example, run these in separate terminals against the same
prepared plan:

```powershell
python experiments/intervention_study.py full --out results/v2-interventions-2026-12-15-final --batch pooled-n08 --resume
python experiments/intervention_study.py full --out results/v2-interventions-2026-12-15-final --batch corrected_hub-n08 --resume
```

Never run two processes for the same batch/output folder. Keep model, configs,
runner and network files fixed throughout execution. Stop workers before
summarizing shared outputs. Each process retains its assigned run seeds, so batch
scheduling does not change the design or random draws.

The estimates above are serial. The subsequent matched
[parallel benchmark](PARALLEL_BENCHMARK.md) measured 2, 4 and 8 workers using
1,264 identical 1,000-tick cases per worker-count test. All final outcomes and
intermediate checkpoints matched the serial reference. Eight workers were
fastest among those tested: the updated full-study estimate is 2.1 days, with a
3.4-day planning allowance. Four workers give 2.7 days with a 4.2-day allowance
and leave more CPU capacity for other work. These are measured-workload forecasts,
not guarantees. The supervised launch procedure is documented in the
[parallel benchmark guide](PARALLEL_BENCHMARK.md#supervised-full-study-execution).

The parallel estimates require the benchmark's per-JVM flags:
`-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1`. Set them through
`JAVA_TOOL_OPTIONS` in each worker's environment when using the existing Python
runner. Each full batch remains a separate process/output folder; dispatch the
longest remaining batches first into a bounded pool of worker slots.

## Outputs and checks

The completed full study is exported by `analyze_interventions.py` to the
[intervention dashboard](../docs/results/interventions/). The
[analysis and dashboard guide](INTERVENTION_RESULTS.md) describes validation,
aggregation, burden units and the reproducible export command.

Raw designs, attempts, trajectories and logs stay in ignored `results/`.
`pilot-summary.csv` gives service, closure, paired changes versus peer-first and
same-rule baselines, and separate resource/effort/debt measures. SD is descriptive
spread across six graph/seed pairs at each size/family, not a confidence interval.

The summary checks original demand identity and reconciles initial support,
customer flows, outside exchanges, subsidies, company grants and credit principal.
NetLogo checks balances, reservations and liabilities every tick. Full aggregator
coverage must give 100% customer service under its ideal guarantee.

`tests/InterventionChecks.java` verifies geography, funding controls, degree
selection, pure unlimited quotes, guarantees/nesting, unchanged support delays,
timed routing, capped draws/repayments, combined ledgers, disabled-intervention
baseline equivalence and the preserved v1 hash. Its local previous-v2 copy is a
regression reference, not another maintained model version.

The published 147,200-run study and raw outputs remain unchanged and cover the
earlier eight sharing/outside/subsidy policies. Reproduce that archived analysis
at commit `d5daf56`. Current fingerprints deliberately prevent mixing those old
files with this intervention experiment or its extended reporter schema.
