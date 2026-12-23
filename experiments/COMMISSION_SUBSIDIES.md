# Commission subsidies in the unified policy experiment

The commission-subsidy block adds 73,600 runs at 50% and 100% subsidy to the
unified policy evaluation. Existing zero-subsidy sharing-plus-external cases
supply the third level. The completed evaluation contains 2,587,200 runs,
including universal-access benchmarks and peer-disabled interventions. The
separate earlier eight-scenario study is not merged.

Both added levels retain network sharing and external fallback and are crossed
with both routing rules, 920 synthetic mutual-willingness networks, and 20 seeds.
All runs last 1,000 ticks. No other added intervention accompanies a subsidy.
The company pays half or all of the ordinary 1% cash commission; sponsor
payments add cash and are reported separately from grants and outstanding credit.
Neither NetLogo model changes.

## Run and monitor

From `ABM/`:

```powershell
python experiments/subsidy_study.py run --source results/v2-interventions-2026-12-15-final --out results/v2-commission-subsidies --workers 8
Get-Content results/v2-commission-subsidies/status.json
Get-Content results/v2-commission-subsidies/stdout.log -Tail 12
```

The runner shares the external-control supervisor and freezes the original
model, public graph library, configuration and runner inputs. It uses the
benchmarked JVM settings `-Xms64m -Xmx1024m -XX:ActiveProcessorCount=1`.
Repeat the same command to resume successful checkpoints. Per-run progress
is in `full/<batch>/attempts.csv`; a completed batch contains 1,600 runs.
The defaults use the existing Java 11 and NetLogo 7.0.3 installation; override
`--java`, `--javac` or `--netlogo-home` where necessary.

A 16-run full-horizon check covers sizes 8 and 24, both generators, both routing
rules and both subsidy levels. All runs passed the financial-ledger checks before
the full extension started. These verification runs are excluded from study totals.

## Validated export

All subsidy runs are complete and validated. Rebuild the unified export with
every completed extension, preserving the existing matched comparisons:

```powershell
python experiments/publish_external_controls.py --source results/v2-interventions-2026-12-15-final --controls results/v2-external-controls-final --subsidies results/v2-commission-subsidies --access-benchmarks results/v2-universal-access --peer-disabled results/v2-peer-disabled --previous docs/results/interventions/data
node experiments/summarize_peer_disabled.cjs
Get-Content results/v2-peer-disabled/publication.json
```

The exporter checks every design value, graph/seed demand match, status and
financial ledger. It adds the two policy cases to the same summaries, graph means
and seed vectors, while verifying that every existing exported outcome remains
unchanged. Only complete validated synthetic results replace the public data.
Raw runs remain in ignored `results/`. This does not commit or push anything.

The dashboard enables the subsidy response curves and a three-level paired
comparison once the new cases exist. Company-paid commissions are a distinct
burden measure. External-only remains the default gain reference; sharing-based
references remain available. The standalone dashboard exporter does not edit
the paper; the unified finalizer updates and renders it separately.

The [universal-access and peer-disabled experiments](PEER_DISABLED_PLAN.md)
include 73,600 runs for two 100%-access benchmarks and 715,200 peer-disabled
intervention runs. Both extensions are complete and included in the dashboard.
