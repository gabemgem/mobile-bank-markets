# Peer-disabled intervention comparisons and universal-access benchmarks

## Universal-access benchmarks

Two new benchmark policies set outside-provider access to 100%: external-only
rebalancing, and network sharing with external fallback. Both retain 500 cash
and float initially, the same transaction demand, four-tick outside settlement,
eight-of-twelve opening schedule, and 500-unit swap limit. They do not add
company funding, staffing, credit or commission subsidies.

The two policies use 920 graphs, 20 seeds and both routing labels: 73,600 runs.
They are complete and validated, as are the 73,600 commission-subsidy runs.
The completed study before the peer-disabled extension contains 1,872,000 runs.

```powershell
python experiments/access_benchmarks.py run --source results/v2-interventions-2026-12-15-final --out results/v2-universal-access --workers 8 --wait-for results/v2-commission-subsidies/status.json
Get-Content results/v2-universal-access/status.json
Get-Content results/v2-universal-access/publication.json
```

External-only at 50% remains the matched reference for existing intervention
cases. The new external-only 100% reference is an additional access benchmark;
comparing a 50%-access intervention against it also changes access.

## Peer-disabled extension

Run the same non-hub interventions with `sharing-mode = No sharing` and
`external-mode = External only`, keeping outside access at 50%. Retain original
kiosks, locations, customer requests, intervention assignments and doses. Use the
existing external-only 50% control; the default refill setting needs no new run.
Only settings within a block vary. Do not cross interventions with one another.

| Policy block | New runs |
| --- | ---: |
| Spread the same extra capital | 18,400 |
| Aggregator coverage, feasible counts plus full coverage | 89,600 |
| Shop-open coverage, 25/50/75/100% | 73,600 |
| Float credit, 250/500/1,000 | 55,200 |
| Refill trigger/target/reserve, 26 nondefault combinations | 478,400 |
| Total | 715,200 |

These totals retain every graph-seed pair. Counts account for feasible aggregator
coverage at each market size and avoid double-counting the full-coverage setting.
Cash hubs stay peer-enabled as requested; spread capital is not a hub and remains
eligible. Peer-disabled commission subsidies generate no payments or behavioral
change, so their existing unsubsidized peer-off control is sufficient.

Use `Peer first` for every peer-disabled case. With no peer offers, there is
only the outside-provider option, so separate routing variants are unnecessary.
Use each peer-disabled run as the common counterfactual for both peer-enabled
routing analyses, and record that reuse explicitly rather than counting it as
an independent replication. No routing-equivalence pilot is required.

The model's minimum reserve still constrains outside exchanges and credit
repayment without peers, so the reserve grid is retained. Having the same
coverage or credit limit does not imply equal realized spending: report grants,
staffing coverage, credit exposure and service separately.

This extension is implemented in `peer_disabled_study.py`. All 715,200 runs
completed without simulation errors, giving 2,587,200 validated runs in total.
The simulations took approximately 10 hours 30 minutes with eight workers.
The completed local dashboard and paper include the results. Eight workers use the
benchmarked `-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1` JVM settings. Inputs
are copied from the original frozen study; neither model is changed. Each batch
resumes successful checkpoints and the pool stops on errors. A process-local
path normalization avoids Java 11's rejection of Windows extended paths.

```powershell
python experiments/peer_disabled_study.py run --source results/v2-interventions-2026-12-15-final --out results/v2-peer-disabled --workers 8
Get-Content results/v2-peer-disabled/status.json
Get-Content results/v2-peer-disabled/finalization.json
Get-Content results/v2-peer-disabled/controller.log -Tail 10
```

`status.json` reports successful/total runs, errors and each batch's state.
Creating `results/v2-peer-disabled/STOP` stops this pool; remove that file before
resuming with the same command. Do not start another controller for this output.

The background finalizer waits for all batches, validates frozen input hashes,
exact designs, matched demand, financial ledgers and zero peer activity. It
preserves every existing public graph/seed/summary field before updating the
local dashboard. One physical off result supplies both routing views; references
are recalculated for each view. The new tab compares direct sharing differences
and differences in intervention gains, using 20 seed blocks rather than counting
the reused views as replications. It also offers a CSV with Holm adjustment
across all reported policies within each generator/routing combination.

```powershell
python experiments/finalize_peer_disabled.py --out results/v2-peer-disabled
```

The finalizer also updates `output/simulation-paper-sections.docx` in the parent
project, preserving existing formatting and citation fields. It uses the bundled
documents Python and a separate hidden Microsoft Word instance to render a
review copy and check the 2,000-word limit before replacing the original. A locked
document is retried without forcing access. Dashboard publication and document
completion are reported separately; no commit or push happens automatically.

## Comparisons and an optional second access layer

For each intervention and graph/seed, report its gain against sharing without
added support when peers are enabled, and against external-only when disabled.
Compare the two gains to quantify how the intervention's effect depends on
sharing. Also report the direct difference between otherwise matched peer-on
and peer-off versions. Preserve matched demand and separate the two ERGM
network generators; retain the conditional seed-block inference already used.

If the question extends to interventions under universal outside access, add
both peer-on and peer-off versions of these five blocks at 100% access. The two
new universal benchmarks supply their controls. This adds another 2,145,600 runs
with both peer-enabled routing rules and one peer-disabled rule. A peer-off-only 100% extension would not isolate the effect
of enabling peers at 100% access. This optional layer is not included in the
primary recommendation or its totals.

`configs/v2-peer-disabled-plan.json`, generated by `plan_peer_disabled.py`,
records exact feasible settings and run counts by market size. Its status is
`design_specification`; live execution status is in the result directory above.
