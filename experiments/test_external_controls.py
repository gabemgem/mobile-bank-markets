"""Verify that controls change sharing access, not the matched experiment design."""
import unittest
import external_controls as controls
import intervention_study as study


class ExternalControlDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec, cls.base, cls.catalog, _ = study.load(study.DEFAULT)

    def test_every_size_and_generator_has_both_rules_and_all_pairs(self):
        total = 0
        for family in self.spec['generators']:
            for n in self.spec['full']['sizes']:
                graphs = study.graphs(self.catalog, family, n, self.spec['full']['replicates'])
                rows = controls.design(self.spec, self.base, graphs)
                self.assertEqual(len(rows), 800)
                self.assertEqual(len({r['run_id'] for r in rows}), 800)
                self.assertEqual({r['selected-market'] for r in rows}, {g['network_id'] for g in graphs})
                self.assertEqual({r['model-seed'] for r in rows}, set(self.spec['full']['seeds']))
                self.assertEqual({r['trading-rule'] for r in rows}, set(self.spec['rules']))
                for row in rows:
                    self.assertEqual(row['sharing-mode'], 'No sharing')
                    self.assertEqual(row['external-mode'], 'External only')
                    self.assertEqual(row['ticks'], self.spec['full']['ticks'])
                    self.assertEqual(row['requests-per-tick'], 2*n)
                    for name, value in self.base.items():
                        if name not in ['sharing-mode', 'external-mode', 'trading-rule']:
                            self.assertEqual(row[name], value, name)
                total += len(rows)
        self.assertEqual(total, 36800)


if __name__ == '__main__':
    unittest.main()
