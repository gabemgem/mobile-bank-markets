import unittest

import analyze_interventions as a


class InterventionAnalysis(unittest.TestCase):
    def fixture(self):
        row = dict.fromkeys(a.RAW, 0.0)
        row.update(n_kiosks=2, requested_count=4, served_count=2, cash_failed_count=2,
                   deposit_requested_value=100, withdrawal_requested_value=100,
                   deposit_served_value=100, withdrawal_served_value=50, service_pct=75,
                   initial_support_cash=100, initial_support_efloat=100,
                   hub_cash_injected=10, aggregator_efloat_injected=20,
                   credit_drawn=30, credit_repaid=10, credit_outstanding=20,
                   credit_peak_outstanding=20, credit_limit_total=100,
                   final_cash=1160, final_efloat=1090)
        return row

    def test_grants_and_credit_are_separate_balanced_ledgers(self):
        row = self.fixture()
        a.validate(row, 2, 1, 500)
        row['credit_outstanding'] += 1
        with self.assertRaisesRegex(ValueError, 'Credit liability'):
            a.validate(row, 2, 1, 500)

    def test_unfunded_cash_and_failed_guarantee_are_rejected(self):
        row = self.fixture()
        row['final_cash'] += 1
        with self.assertRaisesRegex(ValueError, 'Cash ledger'):
            a.validate(row, 2, 1, 500)
        row = self.fixture()
        row['aggregator_served'] = 2
        with self.assertRaisesRegex(ValueError, 'Full aggregator guarantee'):
            a.validate(row, 2, 1, 500)

    def test_value_count_and_per_kiosk_burdens_remain_distinct(self):
        row = self.fixture()
        values = dict(zip(a.METRICS, a.outcomes(row, 70, 72, 2, 1, 60)))
        self.assertEqual(values['service'], 75)
        self.assertEqual(values['transaction_service'], 50)
        self.assertEqual(values['gain_peer'], 5)
        self.assertEqual(values['gain_rule'], 3)
        self.assertEqual(values['gain_external'], 15)
        self.assertEqual(values['cash_grant'], 5)
        self.assertEqual(values['float_grant'], 10)
        self.assertEqual(values['credit_debt'], 10)

    def test_subsidy_is_separate_from_grants_and_credit(self):
        row = self.fixture()
        row.update(subsidy_spent=20, commissions_earned=20, final_cash=1180)
        a.validate(row, 2, 1, 500)
        values = dict(zip(a.METRICS, a.outcomes(row, 70, 72, 2, 1, 60)))
        self.assertEqual(values['subsidy'], 10)
        self.assertEqual(values['cash_grant'], 5)
        self.assertEqual(values['credit_debt'], 10)

    def test_optional_universal_reference_does_not_relabel_existing_gains(self):
        records = []
        for graph, gain in [('a', -2), ('b', 2)]:
            values = dict.fromkeys(a.METRICS, 0.0) | {'service': 50, 'gain_external': 5}
            records.append([graph, 'spread', 'peer'] + [values[k] for k in a.METRICS] + [gain])
        fields = a.METRICS + ['gain_universal'] + a.SPREAD + ['universal_q10', 'universal_q90', 'universal_harm', 'universal_help']
        result = dict(zip(fields, a.summarize(records, universal=True)))
        self.assertEqual(result['gain_external'], 5)
        self.assertEqual(result['gain_universal'], 0)
        self.assertEqual(result['universal_harm'], 50)
        self.assertAlmostEqual(result['universal_q10'], -1.6)

    def test_variation_is_across_graph_means_not_repeated_seed_counts(self):
        records = []
        for graph, gain in [('a', -2), ('b', 2)]:
            values = dict.fromkeys(a.METRICS, 0.0) | {'service': 50 + gain, 'gain_rule': gain, 'gain_peer': gain, 'gain_external': gain + 1}
            records.append([graph, 'spread', 'peer'] + [values[k] for k in a.METRICS])
        result = dict(zip(a.METRICS + a.SPREAD, a.summarize(records)))
        self.assertEqual(result['gain_rule'], 0)
        self.assertEqual(result['rule_harm'], 50)
        self.assertEqual(result['external_harm'], 50)
        self.assertEqual(result['gain_external'], 1)
        self.assertAlmostEqual(result['rule_q10'], -1.6)
        self.assertAlmostEqual(result['rule_q90'], 1.6)


if __name__ == '__main__':
    unittest.main()
