import unittest
import subsidy_study as subsidies
import intervention_study as study
import external_controls as matched


class SubsidyDesign(unittest.TestCase):
    def test_all_pairs_and_only_intended_control_changes(self):
        spec, base, catalog, _ = study.load(study.DEFAULT)
        total = 0
        for family in spec['generators']:
            for n in spec['full']['sizes']:
                graphs = study.graphs(catalog, family, n, spec['full']['replicates'])
                reference = {(r['selected-market'], r['model-seed'], r['trading-rule']): r
                             for r in matched.design(spec, base, graphs)}
                rows = subsidies.design(spec, base, graphs)
                self.assertEqual(len(rows), 1600)
                self.assertEqual(len({r['run_id'] for r in rows}), 1600)
                for row in rows:
                    other = reference[row['selected-market'], row['model-seed'], row['trading-rule']]
                    self.assertIn(row['commission-subsidy-percent'], [50, 100])
                    self.assertEqual(row['sharing-mode'], 'Network sharing')
                    self.assertEqual(row['external-mode'], 'Peers then external')
                    changed = {'run_id', 'point_id', 'scenario', 'block', 'commission-subsidy-percent',
                               'sharing-mode', 'external-mode'}
                    self.assertEqual({k:v for k,v in row.items() if k not in changed},
                                     {k:v for k,v in other.items() if k not in changed})
                total += len(rows)
        self.assertEqual(total, subsidies.RUNS)


if __name__ == '__main__':
    unittest.main()
