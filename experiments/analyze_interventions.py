"""Validate full intervention batches and export compact synthetic dashboard data."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics as stats

import external_controls as controls_study
import subsidy_study
import access_benchmarks
import peer_disabled_study
import intervention_study as study
import run_experiments as h

METRICS = ['service', 'deposit_service', 'withdrawal_service', 'transaction_service',
           'gain_peer', 'gain_rule', 'closed', 'cash_grant', 'float_grant',
           'initial_cash', 'initial_float', 'clients', 'client_pct', 'staff', 'staff_pct',
           'staff_ticks', 'open_travel_ticks', 'supported_trips', 'credit_drawn',
           'credit_repaid', 'credit_debt', 'credit_peak', 'credit_line', 'credit_exposure',
           'peer_trades', 'external_trades', 'hub_degree', 'hub_traffic', 'gain_external', 'subsidy']
RAW = ['service_pct', 'deposit_service_pct', 'withdrawal_service_pct', 'closed_share',
       'requested_count', 'served_count', 'deposit_requested_value', 'withdrawal_requested_value',
       'deposit_served_value', 'withdrawal_served_value', 'closure_failed_count', 'cash_failed_count',
       'efloat_failed_count', 'commissions_earned', 'commissions_paid', 'subsidy_spent',
       'final_cash', 'final_efloat', 'initial_support_cash', 'initial_support_efloat',
       'net_external_cash', 'hub_cash_injected', 'hub_efloat_injected', 'aggregator_cash_injected',
       'aggregator_efloat_injected', 'credit_drawn', 'credit_repaid', 'credit_outstanding',
       'credit_peak_outstanding', 'credit_limit_total', 'credit_exposure_ticks', 'aggregator_served',
       'service_supported', 'service_support_kiosk_ticks', 'avoided_closure_ticks', 'supported_trips',
       'trades_started', 'trades_settled', 'pending_trades', 'external_started', 'external_settled',
       'external_pending', 'n_kiosks', 'n_links', 'cash_hub_degree', 'cash_hub_demand_weight']
GRAPH_FIELDS = ['graph', 'scenario', 'rule'] + METRICS
SPREAD = ['service_q10', 'service_q90', 'rule_q10', 'rule_q90', 'rule_harm', 'rule_help',
          'peer_q10', 'peer_q90', 'peer_harm', 'peer_help',
          'external_q10', 'external_q90', 'external_harm', 'external_help']
SUMMARY_FIELDS = ['family', 'n', 'scenario', 'rule', 'graphs'] + METRICS + SPREAD


def close(actual, expected, name):
    if not math.isfinite(actual) or not math.isfinite(expected) or abs(actual - expected) > 1e-5:
        raise ValueError(f'{name}: {actual} != {expected}')


def validate(v, n, ticks, starting):
    if any(not math.isfinite(value) for value in v.values()):
        raise ValueError('Non-finite result')
    close(v['n_kiosks'], n, 'Kiosk population')
    close(v['requested_count'], 2 * n * ticks, 'Customer request count')
    requested = v['deposit_requested_value'] + v['withdrawal_requested_value']
    served = v['deposit_served_value'] + v['withdrawal_served_value']
    close(v['service_pct'], 100 * served / requested, 'Service calculation')
    close(v['requested_count'] - v['served_count'],
          v['closure_failed_count'] + v['cash_failed_count'] + v['efloat_failed_count'], 'Failure counts')
    flow = v['deposit_served_value'] - v['withdrawal_served_value']
    cash = n * starting + v['initial_support_cash'] + flow + v['net_external_cash'] + v['subsidy_spent'] + v['hub_cash_injected'] + v['aggregator_cash_injected']
    efloat = n * starting + v['initial_support_efloat'] - flow - v['net_external_cash'] + v['hub_efloat_injected'] + v['aggregator_efloat_injected'] + v['credit_drawn'] - v['credit_repaid']
    close(v['final_cash'], cash, 'Cash ledger')
    close(v['final_efloat'], efloat, 'Float ledger')
    close(v['credit_outstanding'], v['credit_drawn'] - v['credit_repaid'], 'Credit liability')
    close(v['commissions_earned'], v['commissions_paid'] + v['subsidy_spent'], 'Commission ledger')
    close(v['trades_started'] - v['trades_settled'], v['pending_trades'], 'Pending peer trades')
    close(v['external_started'] - v['external_settled'], v['external_pending'], 'Pending outside trades')
    if v['credit_outstanding'] < -1e-6 or v['credit_outstanding'] > v['credit_limit_total'] + 1e-5:
        raise ValueError('Credit line exceeded')
    if not 0 <= v['closed_share'] <= 1 or not 0 <= v['service_pct'] <= 100 + 1e-8:
        raise ValueError('Invalid percentage')
    if v['aggregator_served'] == n:
        close(v['service_pct'], 100, 'Full aggregator guarantee')
        close(v['served_count'], v['requested_count'], 'Full aggregator transactions')


def outcomes(v, peer, same, n, ticks, external):
    return [v['service_pct'], v['deposit_service_pct'], v['withdrawal_service_pct'],
            100 * v['served_count'] / v['requested_count'],
            v['service_pct'] - peer, v['service_pct'] - same, 100 * v['closed_share'],
            (v['hub_cash_injected'] + v['aggregator_cash_injected']) / n,
            (v['hub_efloat_injected'] + v['aggregator_efloat_injected']) / n,
            v['initial_support_cash'] / n, v['initial_support_efloat'] / n,
            v['aggregator_served'], 100 * v['aggregator_served'] / n,
            v['service_supported'], 100 * v['service_supported'] / n,
            v['service_support_kiosk_ticks'] / n, v['avoided_closure_ticks'] / n,
            v['supported_trips'] / n, v['credit_drawn'] / n, v['credit_repaid'] / n,
            v['credit_outstanding'] / n, v['credit_peak_outstanding'] / n,
            v['credit_limit_total'] / n, v['credit_exposure_ticks'] / (n * ticks),
            v['trades_settled'] / n, v['external_settled'] / n,
            v['cash_hub_degree'], v['cash_hub_demand_weight'], v['service_pct'] - external, v['subsidy_spent'] / n]


def quantile(values, p):
    ordered = sorted(values)
    place = (len(ordered) - 1) * p
    lo = math.floor(place)
    return ordered[lo] + (ordered[math.ceil(place)] - ordered[lo]) * (place - lo)


def summarize(records, universal=False):
    means = [stats.fmean(row[3 + i] for row in records) for i in range(len(METRICS) + int(universal))]
    spread = [quantile([r[3] for r in records], p) for p in [.1, .9]]
    for metric in ['gain_rule', 'gain_peer', 'gain_external'] + (['gain_universal'] if universal else []):
        index = len(METRICS) if metric == 'gain_universal' else METRICS.index(metric)
        values = [r[3 + index] for r in records]
        spread.extend([quantile(values, .1), quantile(values, .9),
                       100 * sum(v < -.1 for v in values) / len(values),
                       100 * sum(v > .1 for v in values) / len(values)])
    return means + spread


def label(name):
    if name.startswith('off-'):
        return label(name[4:]) + ' · peers disabled'
    if name in access_benchmarks.CASES:
        return {'access100-external': 'External only · 100% outside access',
                'access100-sharing': 'Sharing + external · 100% outside access'}[name]
    if name.startswith('subsidy-'):
        return f'Commission subsidy · {name.split("-")[1]}%'
    if name == 'external':
        return 'External-only rebalancing'
    if name == 'baseline':
        return 'Sharing + external fallback'
    if name == 'spread':
        return 'Spread the same extra capital'
    if name.startswith('cash-'):
        _, mode, degree = name.split('-')
        place = {'highest': 'highest degree', 'random': 'random', 'lowest': 'lowest degree'}[degree]
        return f'{"10×" if mode == "tenfold" else "Unlimited"} cash hub · {place}'
    if name == 'aggregator-full':
        return 'Aggregator · every kiosk guaranteed'
    if name.startswith('aggregator-'):
        count = int(name.split('-')[1])
        return f'Aggregator · {count} {"kiosk" if count == 1 else "kiosks"} guaranteed'
    if name.startswith('support-'):
        return f'Shop stays open · {name.split("-")[1]}% coverage'
    if name.startswith('credit-'):
        return f'Float credit · {int(name.split("-")[1]):,} / kiosk'
    _, trigger, target, reserve = name.split('-')
    return f'Trigger {trigger}% · target {target}% · reserve {reserve}'


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False), encoding='utf-8')


def rounded(row):
    return [round(v, 6) if isinstance(v, float) else v for v in row]


def decorate_metadata(metadata):
    units = dict.fromkeys(METRICS, 'model money units / kiosk')
    for name in ['service', 'deposit_service', 'withdrawal_service', 'transaction_service', 'closed', 'client_pct', 'staff_pct']:
        units[name] = 'percent'
    for name in ['gain_peer', 'gain_rule', 'gain_external']:
        units[name] = 'percentage points'
    for name in ['clients', 'staff']:
        units[name] = 'kiosks'
    for name in ['staff_ticks', 'open_travel_ticks']:
        units[name] = 'kiosk-ticks / kiosk'
    for name in ['supported_trips', 'peer_trades', 'external_trades']:
        units[name] = 'trades or trips / kiosk'
    units.update(hub_degree='mean selected hub degree; -1 when absent',
                 hub_traffic='mean selected hub demand weight; 0 when absent',
                 credit_exposure='time-average end-of-tick outstanding float / kiosk')
    metadata['metric_units'] = units
    metadata['metric_notes'] = {
        'service': 'Value of served deposits plus withdrawals / requested value. This is not GDP or a count of distinct currency units.',
        'transaction_service': 'Served transaction count / requested transaction count.',
        'gain_external': 'Within graph/seed service change versus external-only rebalancing at the same routing label, then seed mean.',
        'gain_peer': 'Within graph/seed service change versus peer-first network sharing plus external fallback without added support, then seed mean.',
        'gain_rule': 'Within graph/seed service change versus same-routing network sharing plus external fallback without added support, then seed mean.',
        'subsidy': 'Company-paid settled peer commissions / kiosk; a cash injection distinct from liquidity guarantees and initial capital.',
        'cash_grant': 'Continuing company cash top-ups; excludes extra initial capital and outside cash/float swaps.',
        'float_grant': 'Continuing company float top-ups; excludes credit principal and initial capital.',
        'credit_debt': 'Terminal unpaid liability; not a grant or a monetary intervention price.',
        'credit_peak': 'Mean of per-run peak aggregate debt / kiosk, not peak of the mean trajectory.',
        'staff_ticks': 'Coverage capacity assumed throughout the run, including supported kiosks not currently travelling.',
        'open_travel_ticks': 'Travelling kiosk-ticks that remain open, normalized by population.'}
    if metadata.get('universal_access_runs'):
        units['gain_universal'] = 'percentage points'
        metadata['metric_notes']['gain_universal'] = 'Paired service change versus universal external-only access; comparisons of 50%-access interventions to this benchmark also change outside access.'
    metadata['analysis_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    metadata['comparison_inference'] = {
        'unit': 'Shared simulation-seed block; average over the common fixed graph library within each seed.',
        'seed_blocks': len(metadata['seeds']),
        'ergm_draws_per_generator': {family: len({v['fit_id'] for key, v in metadata['networks'].items() if key.startswith(family.replace('_', '-') + '-')}) for family in ['pooled', 'corrected_hub']},
        'test': 'Two-sided paired Student t on per-seed policy differences; n_seeds - 1 degrees of freedom.',
        'interval': 'Pointwise unadjusted 95% t interval; not a network-variation band.',
        'multiplicity': 'Holm correction over every pair in the displayed comparison family at current filters.',
        'scope': 'Monte Carlo precision conditional on this fixed synthetic library and model. Does not quantify all network-generation uncertainty or establish a real-market effect.'}
    for name, case in metadata['cases'].items():
        case['label'] = label(name)
    return metadata


def analyze(source, dest, controls, subsidies=None, access=None, peer_disabled=None):
    spec, base, catalog, identity = study.load(study.DEFAULT)
    plan = json.loads((source / 'plan.json').read_text())
    if plan['fingerprint'] != identity['fingerprint']:
        raise ValueError('Analysis configuration/model differ from saved study')
    frozen = json.loads((source / 'supervisor/snapshot.json').read_text())
    for name, expected in frozen['input_hashes'].items():
        if hashlib.sha256((source / 'frozen-inputs' / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Frozen input changed: {name}')
    control_plan = json.loads((controls / 'plan.json').read_text())
    control_status = json.loads((controls / 'status.json').read_text())
    if control_plan['original_fingerprint'] != identity['fingerprint'] or control_status['state'] != 'complete':
        raise ValueError('Matched external-only controls are incomplete or use another source study')
    for name, expected in control_plan['input_hashes'].items():
        if hashlib.sha256((controls / 'frozen-inputs' / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Control frozen input changed: {name}')
    subsidy_plan = None
    if subsidies is not None:
        subsidy_plan = json.loads((subsidies / 'plan.json').read_text())
        subsidy_status = json.loads((subsidies / 'status.json').read_text())
        if subsidy_plan['original_fingerprint'] != identity['fingerprint'] or subsidy_status['state'] != 'complete':
            raise ValueError('Matched subsidies are incomplete or use another source study')
        for name, expected in subsidy_plan['input_hashes'].items():
            if hashlib.sha256((subsidies / 'frozen-inputs' / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f'Subsidy frozen input changed: {name}')
    access_plan = None
    if access is not None:
        access_plan = json.loads((access / 'plan.json').read_text())
        access_status = json.loads((access / 'status.json').read_text())
        if access_plan['original_fingerprint'] != identity['fingerprint'] or access_status['state'] != 'complete':
            raise ValueError('Universal-access benchmarks are incomplete or use another source study')
        for name, expected in access_plan['input_hashes'].items():
            if hashlib.sha256((access / 'frozen-inputs' / name).read_bytes()).hexdigest() != expected:
                raise ValueError(f'Access benchmark frozen input changed: {name}')
    off_plan = None
    if peer_disabled is not None:
        off_plan = json.loads((peer_disabled/'plan.json').read_text())
        off_status = json.loads((peer_disabled/'status.json').read_text())
        if off_plan['original_fingerprint'] != identity['fingerprint'] or off_status['state'] != 'complete':
            raise ValueError('Peer-disabled comparisons are incomplete or use another source study')
        if off_plan['rules'] != ['Peer first']:
            raise ValueError('Expected exactly one peer-disabled routing rule')
        for name, expected in off_plan['input_hashes'].items():
            if hashlib.sha256((peer_disabled/'frozen-inputs'/name).read_bytes()).hexdigest() != expected:
                raise ValueError(f'Peer-disabled frozen input changed: {name}')
    case_meta = {'external': {'label': label('external'), 'block': 'external',
                             'settings': {'sharing-mode': 'No sharing', 'external-mode': 'External only'}}}
    if subsidies is not None:
        for level in subsidy_study.LEVELS:
            case_meta[f'subsidy-{level}'] = {'label': label(f'subsidy-{level}'), 'block': 'subsidy',
                                           'settings': {'commission-subsidy-percent': level}}
    if access is not None:
        for name, changes in access_benchmarks.CASES.items():
            case_meta[name] = {'label': label(name), 'block': 'access100', 'settings': changes}
    control_total = subsidy_total = access_total = off_total = 0
    metric_count = len(METRICS) + int(access is not None)
    graph_fields = GRAPH_FIELDS + (['gain_universal'] if access is not None else [])
    summary_fields = (['family', 'n', 'scenario', 'rule', 'graphs'] + METRICS +
                      (['gain_universal'] if access is not None else []) + SPREAD +
                      (['universal_q10', 'universal_q90', 'universal_harm', 'universal_help'] if access is not None else []))
    chunks = defaultdict(list)
    seed_chunks = defaultdict(list)
    summary_groups = defaultdict(list)
    inputs, total, graph_count = [], 0, 0
    for batch in (b for b in plan['batches'] if b['phase'] == 'full'):
        family, n = batch['generator'], batch['n']
        folder = source / 'full' / batch['batch']
        manifest = json.loads((folder / 'manifest.json').read_text())
        if manifest['config']['intervention_identity'] != identity:
            raise ValueError(f'Batch inputs differ: {batch["batch"]}')
        graphs = study.graphs(catalog, family, n, spec['full']['replicates'])
        planned = study.design(spec, base, graphs, spec['full']['seeds'], spec['full']['ticks'], full=True)
        path = folder / 'results.csv'
        with path.open(newline='', encoding='utf-8') as handle:
            rows = list(csv.DictReader(handle))
        actual = {r['run_id']: r for r in rows}
        if len(rows) != len(actual) or set(actual) != {r['run_id'] for r in planned} or len(rows) != batch['runs']:
            raise ValueError(f'Incomplete, duplicate or unexpected cases: {batch["batch"]}')
        control_folder = controls / 'full' / batch['batch']
        control_manifest = json.loads((control_folder / 'manifest.json').read_text())
        if control_manifest['config']['intervention_identity'] != identity:
            raise ValueError('External controls use different study inputs')
        control_design = controls_study.design(spec, base, graphs)
        control_path = control_folder / 'results.csv'
        with control_path.open(newline='', encoding='utf-8') as handle:
            control_rows = list(csv.DictReader(handle))
        matched = {r['run_id']: r for r in control_rows}
        if len(control_rows) != len(matched) or set(matched) != {r['run_id'] for r in control_design}:
            raise ValueError(f'Incomplete external controls: {batch["batch"]}')
        if set(actual) & set(matched):
            raise ValueError('Duplicate intervention/control IDs')
        externals = {(r['selected-market'], r['model-seed'], r['trading-rule']): r for r in matched.values()}
        actual.update(matched)
        planned.extend(control_design)
        control_total += len(control_rows)
        inputs.append({'batch': 'external/' + batch['batch'], 'runs': len(control_rows),
                       'sha256': hashlib.sha256(control_path.read_bytes()).hexdigest()})
        del rows, control_rows, matched
        if subsidies is not None:
            subsidy_folder = subsidies / 'full' / batch['batch']
            subsidy_manifest = json.loads((subsidy_folder / 'manifest.json').read_text())
            if subsidy_manifest['config']['intervention_identity'] != identity:
                raise ValueError('Subsidies use different study inputs')
            subsidy_design = subsidy_study.design(spec, base, graphs)
            subsidy_path = subsidy_folder / 'results.csv'
            with subsidy_path.open(newline='', encoding='utf-8') as handle:
                subsidy_rows = list(csv.DictReader(handle))
            added = {r['run_id']: r for r in subsidy_rows}
            if len(added) != len(subsidy_rows) or set(added) != {r['run_id'] for r in subsidy_design}:
                raise ValueError(f'Incomplete subsidy cases: {batch["batch"]}')
            if set(actual) & set(added):
                raise ValueError('Duplicate subsidy IDs')
            actual.update(added)
            planned.extend(subsidy_design)
            subsidy_total += len(subsidy_rows)
            inputs.append({'batch': 'subsidy/' + batch['batch'], 'runs': len(subsidy_rows),
                           'sha256': hashlib.sha256(subsidy_path.read_bytes()).hexdigest()})
            del subsidy_rows, added
        universals = {}
        if access is not None:
            access_folder = access / 'full' / batch['batch']
            access_manifest = json.loads((access_folder / 'manifest.json').read_text())
            if access_manifest['config']['intervention_identity'] != identity:
                raise ValueError('Access benchmarks use different study inputs')
            access_design = access_benchmarks.design(spec, base, graphs)
            access_path = access_folder / 'results.csv'
            with access_path.open(newline='', encoding='utf-8') as handle:
                access_rows = list(csv.DictReader(handle))
            added = {r['run_id']: r for r in access_rows}
            if len(added) != len(access_rows) or set(added) != {r['run_id'] for r in access_design}:
                raise ValueError(f'Incomplete access benchmarks: {batch["batch"]}')
            if set(actual) & set(added):
                raise ValueError('Duplicate access benchmark IDs')
            universals = {(r['selected-market'], r['model-seed'], r['trading-rule']): r
                          for r in added.values() if r['scenario'].startswith('access100-external-')}
            actual.update(added)
            planned.extend(access_design)
            access_total += len(access_rows)
            inputs.append({'batch': 'access100/' + batch['batch'], 'runs': len(access_rows),
                           'sha256': hashlib.sha256(access_path.read_bytes()).hexdigest()})
            del access_rows, added
        if peer_disabled is not None:
            off_folder = peer_disabled/'full'/batch['batch']
            off_manifest = json.loads((off_folder/'manifest.json').read_text())
            if off_manifest['config']['intervention_identity'] != identity:
                raise ValueError('Peer-disabled comparisons use different study inputs')
            off_design = peer_disabled_study.design(spec, base, graphs)
            off_path = off_folder/'results.csv'
            with off_path.open(newline='', encoding='utf-8') as handle:
                off_rows = list(csv.DictReader(handle))
            added = {r['run_id']: r for r in off_rows}
            if len(added) != len(off_rows) or set(added) != {r['run_id'] for r in off_design}:
                raise ValueError(f'Incomplete peer-disabled cases: {batch["batch"]}')
            if set(actual) & set(added):
                raise ValueError('Duplicate peer-disabled IDs')
            actual.update(added)
            planned.extend(off_design)
            off_total += len(off_rows)
            inputs.append({'batch': 'peer-disabled/'+batch['batch'], 'runs': len(off_rows),
                           'sha256': hashlib.sha256(off_path.read_bytes()).hexdigest()})
            del off_rows, added
        baselines = {(r['selected-market'], r['model-seed'], r['trading-rule']): r for r in actual.values() if r['block'] == 'baseline'}
        graph_sums = {}
        seed_sums = {}
        seed_index = {str(seed): index for index, seed in enumerate(spec['full']['seeds'])}
        for expected in planned:
            row = actual.pop(expected['run_id'])
            if row['status'] != 'ok':
                raise ValueError(f'Failed run: {row["run_id"]}')
            for key, value in expected.items():
                if row[key] != str(value):
                    try:
                        match = float(row[key]) == float(value)
                    except (ValueError, TypeError):
                        match = False
                    if not match:
                        raise ValueError(f'Run controls differ: {row["run_id"]}: {key}')
            v = {key: float(row[key]) for key in RAW}
            validate(v, n, spec['full']['ticks'], base['starting-balance'])
            is_off = row['scenario'].startswith('off-')
            if is_off:
                if row['sharing-mode'] != 'No sharing' or row['external-mode'] != 'External only' or row['trading-rule'] != 'Peer first':
                    raise ValueError('Peer-disabled rebalancing settings differ')
                for field in ['trades_started', 'trades_settled', 'pending_trades',
                              'commissions_paid', 'commissions_earned', 'subsidy_spent']:
                    close(v[field], 0, f'Peer-disabled exclusion: {field}')
            if row['block'] == 'external' or row['scenario'].startswith('access100-external-'):
                for field in ['trades_started', 'trades_settled', 'commissions_paid', 'commissions_earned',
                              'subsidy_spent', 'initial_support_cash', 'initial_support_efloat',
                              'hub_cash_injected', 'hub_efloat_injected', 'aggregator_cash_injected',
                              'aggregator_efloat_injected', 'aggregator_served', 'service_supported', 'credit_drawn']:
                    close(v[field], 0, f'External-only exclusion: {field}')
            key = row['selected-market'], row['model-seed']
            peer = baselines[key + ('Peer first',)]
            same = baselines[key + (row['trading-rule'],)]
            external = externals[key + (row['trading-rule'],)]
            for field in ['requested_count', 'deposit_requested_value', 'withdrawal_requested_value']:
                close(v[field], float(peer[field]), 'Paired customer demand')
                close(v[field], float(external[field]), 'External-control customer demand')
            scenario, original_rule = row['scenario'].rsplit('-', 1)
            # One physical peer-off run supplies both views. References are recomputed
            # for each view; copies never add seed blocks or count as new simulations.
            for rule in (['peer', 'timed'] if is_off else [original_rule]):
                if (scenario, rule) not in seed_sums:
                    seed_sums[scenario, rule] = [[0.0] * len(seed_index), [0] * len(seed_index)]
                seed_totals, seed_counts = seed_sums[scenario, rule]
                index = seed_index[row['model-seed']]
                seed_totals[index] += v['service_pct']
                seed_counts[index] += 1
                key = row['selected-market'], scenario, rule
                count, sums = graph_sums.get(key, [0, [0.0] * metric_count])
                route = 'Peer first' if rule == 'peer' else 'Fastest full refill'
                match_key = row['selected-market'], row['model-seed'], route
                same, external = baselines[match_key], externals[match_key]
                values = outcomes(v, float(peer['service_pct']), float(same['service_pct']), n, spec['full']['ticks'], float(external['service_pct']))
                if access is not None:
                    universal = universals[match_key]
                    values.append(v['service_pct'] - float(universal['service_pct']))
                    for field in ['requested_count', 'deposit_requested_value', 'withdrawal_requested_value']:
                        close(v[field], float(universal[field]), 'Universal-access paired demand')
                graph_sums[key] = [count + 1, [a + b for a, b in zip(sums, values)]]
        for case in study.scenarios(spec, base, n, full=True):
            name, _ = case['id'].rsplit('-', 1)
            case_meta[name] = {'label': label(name), 'block': case['block'],
                               'settings': {k: v for k, v in case['settings'].items() if k != 'trading-rule'}}
            if peer_disabled is not None and case['block'] in peer_disabled_study.BLOCKS:
                case_meta['off-'+name] = {'label': label('off-'+name), 'block': 'off-'+case['block'],
                    'paired_case': name, 'peer_mode': 'disabled',
                    'settings': case_meta[name]['settings'] | {'sharing-mode': 'No sharing',
                        'external-mode': 'External only', 'commission-subsidy-percent': 0, 'trading-rule': 'Peer first'}}
        for (scenario, rule), (totals, counts) in seed_sums.items():
            if any(count != len(graphs) for count in counts):
                raise ValueError('Incomplete graphs within seed block')
            values = [round(value / count, 12) for value, count in zip(totals, counts)]
            record = [n, scenario, rule, len(graphs), values]
            seed_chunks[family, case_meta[scenario]['block']].append(record)
            if scenario == f'aggregator-{n}':
                seed_chunks[family, 'aggregator'].append([n, 'aggregator-full', rule, len(graphs), values])
            if scenario == f'off-aggregator-{n}':
                seed_chunks[family, 'off-aggregator'].append([n, 'off-aggregator-full', rule, len(graphs), values])
        for (graph, scenario, rule), (count, sums) in graph_sums.items():
            if count != len(spec['full']['seeds']):
                raise ValueError('Incomplete repetitions per network')
            record = [graph, scenario, rule] + [value / count for value in sums]
            block = case_meta[scenario]['block']
            chunks[family, block].append(record)
            summary_groups[family, n, scenario, rule].append(record)
            summary_groups[family, 0, scenario, rule].append(record)
            graph_count += 1
            if scenario == f'aggregator-{n}':
                alias = [graph, 'aggregator-full', rule] + record[3:]
                chunks[family, block].append(alias)
                summary_groups[family, n, 'aggregator-full', rule].append(alias)
                summary_groups[family, 0, 'aggregator-full', rule].append(alias)
            if scenario == f'off-aggregator-{n}':
                alias = [graph, 'off-aggregator-full', rule] + record[3:]
                chunks[family, block].append(alias)
                summary_groups[family, n, 'off-aggregator-full', rule].append(alias)
                summary_groups[family, 0, 'off-aggregator-full', rule].append(alias)
        total += batch['runs']
        inputs.append({'batch': batch['batch'], 'runs': batch['runs'], 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        print(f'{batch["batch"]}: {batch["runs"]:,} validated; total {total:,}', flush=True)
    if total != plan['totals']['full']:
        raise ValueError('Full design incomplete')
    if control_total != control_plan['runs']:
        raise ValueError('External control design incomplete')
    if subsidies is not None and (subsidy_total != subsidy_plan['runs'] or subsidy_total != subsidy_study.RUNS):
        raise ValueError('Subsidy design incomplete')
    if access is not None and (access_total != access_plan['runs'] or access_total != access_benchmarks.RUNS):
        raise ValueError('Universal-access design incomplete')
    if peer_disabled is not None and (off_total != off_plan['runs'] or off_total != peer_disabled_study.RUNS):
        raise ValueError('Peer-disabled design incomplete')
    intervention_total = total
    total += control_total + subsidy_total + access_total + off_total
    case_meta['aggregator-full'] = {'label': label('aggregator-full'), 'block': 'aggregator', 'settings': {'aggregator-coverage-count': 'all kiosks'}}
    if peer_disabled is not None:
        case_meta['off-aggregator-full'] = {'label': label('off-aggregator-full'), 'block': 'off-aggregator',
            'paired_case': 'aggregator-full', 'peer_mode': 'disabled', 'settings': {
                'aggregator-coverage-count': 'all kiosks', 'sharing-mode': 'No sharing', 'external-mode': 'External only',
                'commission-subsidy-percent': 0, 'trading-rule': 'Peer first'}}
    summaries = [list(key) + [len(records)] + summarize(records, universal=access is not None) for key, records in sorted(summary_groups.items())]
    for (family, block), records in chunks.items():
        write_json(dest / f'graphs-{family}-{block}.json', {'fields': graph_fields, 'rows': [rounded(r) for r in records]})
    for (family, block), records in seed_chunks.items():
        write_json(dest / f'seeds-{family}-{block}.json', {
            'fields': ['n', 'scenario', 'rule', 'graphs', 'values'],
            'seed_ids': spec['full']['seeds'], 'rows': records})
    write_json(dest / 'summaries.json', {'fields': summary_fields, 'rows': [rounded(r) for r in summaries]})
    networks = {r['network_id']: {k: float(r[k]) for k in ['n_nodes', 'density', 'clustering', 'max_degree', 'n_isolates', 'n_components']} | {'fit_id': r['fit_id']} for r in catalog if int(r['n_nodes']) in spec['full']['sizes']}
    metadata = {'created_utc': datetime.now(timezone.utc).isoformat(), 'runs': total, 'graphs': len(networks),
                'intervention_runs': intervention_total + subsidy_total + access_total // 2 + off_total, 'original_intervention_runs': intervention_total,
                'subsidy_runs': subsidy_total, 'universal_access_runs': access_total,
                'peer_disabled_runs': off_total,
                'peer_disabled_reuse': 'Only Peer first was simulated. The same physical off run appears in both routing views, with route-specific references; these views are not independent replications.',
                'peer_disabled_plan_sha256': hashlib.sha256((peer_disabled/'plan.json').read_bytes()).hexdigest() if peer_disabled is not None else None,
                'external_50_control_runs': control_total, 'external_control_runs': control_total + access_total // 2,
                'subsidy_plan_sha256': hashlib.sha256((subsidies / 'plan.json').read_bytes()).hexdigest() if subsidies is not None else None,
                'default_reference': 'external', 'control_plan_sha256': hashlib.sha256((controls / 'plan.json').read_bytes()).hexdigest(),
                'graph_outcomes': graph_count, 'seeds': spec['full']['seeds'], 'ticks': spec['full']['ticks'],
                'fingerprint': identity['fingerprint'], 'source_revision': frozen['revision'],
                'model_sha256': identity['sha256']['MobileBankMarkets_v2.nlogox'], 'base': base,
                'cases': case_meta, 'networks': networks, 'inputs': inputs,
                'validation': ['All 46 original intervention batches and all 46 matched external-only batches; exact run IDs', 'All controls match design, including subsidy rates and disabled companion interventions',
                    'All status values ok and all metrics finite', 'Paired customer demand matches',
                    'Cash, float, commission, credit and pending-trade ledgers', 'Full aggregator guarantee'],
                'aggregation': '20 matched seeds averaged per graph; then equal-weight graph means. n=0 means all sizes. Quantiles describe graph variation, not confidence intervals. Harm means gain below -0.1 percentage points. aggregator-full aliases the feasible full-coverage case at each size.'}
    if off_total:
        metadata['validation'].extend(['All 46 peer-disabled batches; exact one-rule design and frozen inputs',
                                      'Zero peer trades, pending peer trades, commissions and subsidies without peers'])
        metadata['aggregation']+=' Peer-disabled outcomes and seed vectors are reused in both routing views, without adding physical runs or independent seed blocks. Graph-outcome counts include these derived routing views.'
    write_json(dest / 'metadata.json', decorate_metadata(metadata))
    with (dest / 'summary.csv').open('w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(summary_fields)
        writer.writerows(rounded(row) for row in summaries)
    print(f'Exported {total:,} validated runs, {graph_count:,} graph outcomes and {len(summaries):,} summary cells.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--subsidies', type=Path)
    parser.add_argument('--access-benchmarks', type=Path)
    parser.add_argument('--peer-disabled', type=Path)
    parser.add_argument('--dest', type=Path, default=h.ABM / 'docs/results/interventions/data')
    args = parser.parse_args()
    analyze(args.source, args.dest, args.controls, args.subsidies, args.access_benchmarks, args.peer_disabled)
