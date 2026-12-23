# Full intervention-study results

The dashboard at `docs/results/interventions/` presents the validated unified
policy evaluation: the original 1,688,000 runs, 36,800 matched 50%-access
external-only controls, 73,600 commission-subsidy runs and 73,600 universal-access
benchmarks. All 715,200 matched peer-disabled intervention runs are also complete
and validated, giving 2,587,200 physical runs in total.
All use 920 public synthetic networks, 20 matched seeds and 1,000 ticks.
Peer-enabled cases use both routing rules; the new peer-disabled interventions
use Peer first once, reused in both routing views. Network size is 2–24 operators.
No real survey files are needed or exported. Both NetLogo model files are unchanged.

## Rebuild and preview

From `ABM/`, using Python 3.10+ and the matching study inputs:

```powershell
python experiments/publish_external_controls.py --source results/v2-interventions-2026-12-15-final --controls results/v2-external-controls-final --subsidies results/v2-commission-subsidies --access-benchmarks results/v2-universal-access --peer-disabled results/v2-peer-disabled --previous results/v2-peer-disabled/dashboard-before
node experiments/summarize_peer_disabled.cjs
python -m unittest discover -s experiments -p 'test_*.py'
node --test tests/pairwise_stats.test.cjs
python experiments/sync_project_page.py
python -m http.server 8765 --bind 127.0.0.1 --directory docs
```

Open `http://127.0.0.1:8765/results/interventions/`. Pages serves the same static
HTML/JS/CSS and JSON under the existing project path after publication. All links
are relative to retain custom-domain/subdirectory hosting. No build step, CDN,
remote font or third-party service is required. Opening the HTML through
`file://` does not support its JSON fetches; use HTTP.

The exporter refuses incomplete/unexpected run IDs, changed controls, failed
statuses, non-finite metrics, mismatched frozen inputs or unequal paired customer
demand. It reconciles cash, float, credit, commissions and pending transfers,
recalculates service, checks population/request counts and verifies the full
aggregator guarantee. Public graph/policy/routing outcomes come from validated
final snapshots. Metadata counts distinguish physical runs from derived routing
views; full-coverage aliases and reused peer-disabled views add no simulations.
Intermediate trajectories are not analyzed here.

## Reading the comparisons

Each seed's service percentage is paired with the same graph/seed reference.
The exporter averages those 20 values within a graph, then weights graphs equally.
The all-size comparison weights each size equally because the library contains
20 graphs at every size in each family. It does not weight larger markets by
transaction volume. Keep the pooled primary and corrected hub sensitivity
generators separate; they are alternative structural assumptions.

The default reference is **external-only rebalancing**: no peer sharing and no
added company intervention. It retains 50% outside-provider access, 3+1 ticks of
travel/service, opening for 8/12 ticks, and the 500 exchange limit. Both routing
labels are run explicitly, using the original model and network library.

The selector also retains **sharing plus external fallback, same routing** and
**sharing plus external fallback, peer first**. These are the original references.
Relative to external-only, a supported-sharing scenario combines the effect of
sharing with its added intervention. Relative to sharing plus external, it measures
the incremental effect of that intervention. A loss against the latter need not
be a loss against external-only. Zero support/credit in the numerical curves still
includes sharing. The outlined refill cell marks default sharing parameters, not
necessarily zero gain against the selected reference.

The **Sharing enabled / disabled** view compares spread capital, aggregator
coverage, shop-open support, credit and each nondefault refill combination with
its matched outside-only counterpart. Its direct contrast is intervention with
sharing minus intervention without sharing. Its difference-in-gains contrast
subtracts the intervention's improvement over the appropriate no-support control
in each peer mode. These answer different questions. Both retain 50% access.
Only Peer first is simulated without peers, and the same off seed vector is
reused for both peer-on routing analyses. Each selected-policy view adjusts two
tests with Holm; the all-size CSV additionally adjusts across all reported
policies and both contrasts within each generator/routing combination. Market
sizes are restricted to those eligible for every term of a contrast.

The external-only scenario is itself selectable in the policy table, network
plots and statistical comparison family. Its paired gain against itself is zero.
Changing the common reference preserves policy-versus-policy differences, tests
and intervals when the compared policies and eligible cohort are unchanged.
Service is the fraction of requested deposit/withdrawal **value** served, distinct
from the fraction of transaction **counts** served. It does not measure GDP.

Graph harm means a graph-average paired change below −0.1 percentage points.
The 10–90% range and cumulative distribution describe variation across graph
means, not confidence intervals or individual seed outcomes. Shared ERGM parameter
draws and 20 finite seeds do not justify treating every run as independent evidence.

Finite hubs and the spread control add exactly the same 4,500 cash plus 4,500
float per market. Unlimited hubs and aggregator guarantees are not equal-budget
alternatives. The dashboard reports initial balances, continuing cash/float
grants, staffing coverage and unpaid credit separately. Credit principal is a
liability and staffing coverage assumes sufficient capacity; no cost prices or
common monetary cost-effectiveness score are invented.

Fixed aggregator counts apply only where feasible. Other full-coverage cases
are combined in the virtual `aggregator-full` view. It aliases an existing
full-coverage run at each size, rather than adding experiments. Coverage curves
keep each market size separate to avoid comparing points from different eligible
populations. Shop-open percentages are requested coverage; actual coverage can
differ through rounding to whole kiosks.

## Export format

- `metadata.json`: fixed controls, case changes, metric units/notes, source hashes,
  synthetic network structure and validation checks.
- `summaries.json` and `summary.csv`: 4,672 size/scenario/routing summary cells.
  Size `0` denotes the equal-weight all-size aggregate.
- `graphs-<generator>-<block>.json`: graph means, fetched lazily only for the
  selected intervention block. Arrays have an explicit `fields` schema.

The browser can download the filtered policy table or the selected graph means.
Raw runs, attempts, logs, frozen sources and trajectories remain ignored in
`results/`. Only synthetic aggregate/graph-mean outputs are staged for the site.
Six-decimal exports preserve practical display precision; accounting validation
uses unrounded values before export.

## Paired statistical comparisons

The Statistical comparisons tab tests **Monte Carlo simulation-seed uncertainty,
conditional on the existing fixed synthetic network library**. It is deliberately
distinct from the descriptive variation across graph means elsewhere in the
dashboard. Each generator contains four reused ERGM parameter bootstrap draws,
not 460 independent fitted-model draws.

For policies A and B, first intersect the eligible market sizes/graphs for every
policy in the displayed family. For each model seed, average service(A) minus
service(B) over that identical fixed graph cohort. This yields 20 paired seed-block
differences, regardless of whether the cohort contains 20 or 460 graphs. The
within-seed aggregation retains dependence caused by reusing seeds across graphs;
the t test uses 19 degrees of freedom, not graph count times seed count. Its
assumptions are independent seed blocks and an approximately normal distribution
of aggregate seed differences. It does not include uncertainty over new networks
or unobserved real markets.

Because both intervention gains use the same baseline, their difference is the
same as the difference in customer value served. Changing the common baseline
selector cannot change this contrast. Network generator, market size and routing
filters still apply. Fixed graph counts at each size make per-size seed summaries
sufficient; the software rejects incomplete seed vectors or a partial graph cohort.

The displayed confidence intervals are **unadjusted, pointwise 95% Student t
intervals**. Decisions use two-sided p-values with **Holm correction over all
pairs of the 2–6 displayed policies**, at a family-wise 5% level under the test
assumptions. The default finite-hub family contains highest, lowest and random
placements, giving three tests. Correction does not cover earlier or subsequent
filter/family choices, so the interactive analysis remains exploratory. An
unadjusted interval may exclude zero even when the corrected test does not reject.
Constant seed differences receive no p-value/interval instead of an automatic
significance claim.

Hollow points show mean differences within the four shared ERGM draws,
descriptively. They are neither seed confidence bounds nor independent extra
replications for the t test. The editable small-gap threshold is illustrative,
not a calibrated cost-benefit or equivalence margin. A non-significant result is
not evidence of equality.

For the primary pooled family, all sizes, peer-first rule, highest minus lowest
finite-hub placement is **+0.068285 pp**. Its pointwise 95% seed interval is
**[+0.008193, +0.128377] pp**, raw p **0.028035**, and three-comparison Holm p
**0.084106**. It is not detected at the adjusted 5% threshold. These figures
are conditional simulation results, not evidence of an empirical banking effect.

New `seeds-<generator>-<block>.json` files retain the ordered 20 seed IDs and
the graph-average service for each seed at each size/scenario/routing combination.
They contain no individual customer records. Pairwise CSV downloads include the
full comparison family, common sizes/graphs, effect, interval, raw/adjusted p-values
and inference scope. `pairwise-stats.js` uses no third-party runtime dependency;
numeric references in its Node tests were checked against R 4.5.0 `pt`, `qt`,
`t.test` and `p.adjust`.

Method references: [paired observations (NIST)](https://www.itl.nist.gov/div898/handbook/prc/section3/prc311.htm)
and [multiple-comparison adjustment (R)](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html).


## Run the matched external-only controls

The original 1,688,000 intervention runs are reused without modification. The
sidecar runner copies their frozen inputs into its own ignored output directory,
then dispatches 46 resumable batches through at most eight workers. Both routing
labels are included: 920 graphs × 20 seeds × 2 rules = 36,800 additional runs.
There is no performance benchmark step.

```powershell
python experiments/external_controls.py run --source results/v2-interventions-2026-12-15-final --out results/v2-external-controls-final --workers 8
Get-Content results/v2-external-controls-final/status.json
Get-Content results/v2-external-controls-final/stdout.log -Tail 12
```

The default Java paths target the existing Java 11 and NetLogo 7.0.3 installation;
`--java`, `--javac` and `--netlogo-home` can override them. JVM settings are
`-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1`. Run the same command to resume;
completed checkpoints are retained and changed frozen inputs are rejected.
`full/<batch>/attempts.csv` provides per-run checkpoints while a batch is active.
The exporter requires every control batch to complete successfully, validates
all frozen input hashes and design fields, and checks the same financial ledgers
as the original study. `metadata.json` distinguishes intervention/control counts
and records hashes for both sets of result files. No raw runs are published.


To wait for completion and refresh the local dashboard automatically, run this
in a second terminal while the controls run:

```powershell
python experiments/publish_external_controls.py --source results/v2-interventions-2026-12-15-final --controls results/v2-external-controls-final --previous docs/results/interventions/data --wait
Get-Content results/v2-external-controls-final/publication.json
```

The publisher exports into an ignored staging directory, verifies that every
existing graph/summary/seed field is unchanged, checks paired external gains,
then replaces complete dashboard data files with metadata last. It does not
commit, push or deploy the site. On failure, inspect `publication.json`; the
previous dashboard data remain available. While controls are pending, the page
shows the existing sharing reference and enables external-only automatically
once the validated metadata is available.


## Unified commission-subsidy extension

The [commission-subsidy guide](COMMISSION_SUBSIDIES.md) specifies the additional
73,600 matched runs and the unified 1,798,400-run design. Pass `--subsidies` to
the exporter/publisher to include them after completion. The exported `subsidy`
metric is settled company-paid peer commissions per kiosk, separate from grants
and credit. Existing results remain unchanged; no earlier eight-scenario outputs
are imported into the unified evaluation.
