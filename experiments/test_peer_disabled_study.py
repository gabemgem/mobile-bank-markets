import unittest
from pathlib import Path

import intervention_study as study
import peer_disabled_study as off


class PeerDisabledDesign(unittest.TestCase):
    def test_matched_controls_and_full_plan_count(self):
        spec, base, catalog, _ = study.load(study.DEFAULT)
        total = 0
        for n in spec['full']['sizes']:
            graphs = study.graphs(catalog, 'pooled', n, spec['full']['replicates'])[:1]
            seeds = spec['full']['seeds'][:1]
            small = spec | {'rules': ['Peer first'], 'full': spec['full'] | {'seeds': seeds}}
            original = {r['run_id']: r for r in study.design(small, base, graphs, seeds, small['full']['ticks'], full=True)}
            rows = off.design(small, base, graphs)
            total += len(rows) * 40 * len(spec['full']['seeds'])
            self.assertEqual(len(rows), len({r['run_id'] for r in rows}))
            for row in rows:
                before = original[row['run_id'].removeprefix('off-')]
                changed = {'run_id', 'point_id', 'scenario', 'block', 'sharing-mode', 'external-mode', 'commission-subsidy-percent'}
                self.assertEqual({k:v for k,v in row.items() if k not in changed},
                                 {k:v for k,v in before.items() if k not in changed})
                self.assertEqual(row['trading-rule'], 'Peer first')
                self.assertEqual(row['sharing-mode'], 'No sharing')
                self.assertEqual(row['external-mode'], 'External only')
                self.assertIn(before['block'], off.BLOCKS)
        self.assertEqual(total, off.RUNS)

    def test_java_compatible_paths(self):
        self.assertEqual(str(off.desktop_path('\\\\?\\E:\\study\\classes')), str(Path('E:\\study\\classes')))
        self.assertEqual(str(off.desktop_path('\\\\?\\UNC\\server\\study')), str(Path('\\\\server\\study')))


if __name__ == '__main__':
    unittest.main()
