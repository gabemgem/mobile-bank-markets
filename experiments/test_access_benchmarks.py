import unittest
import plan_peer_disabled
import access_benchmarks as access
import external_controls as matched
import intervention_study as study


class AccessBenchmarks(unittest.TestCase):
    def test_both_benchmarks_preserve_matched_conditions(self):
        spec, base, catalog, _ = study.load(study.DEFAULT)
        total = 0
        for family in spec['generators']:
            for n in spec['full']['sizes']:
                graphs = study.graphs(catalog, family, n, spec['full']['replicates'])
                originals = {(r['selected-market'],r['model-seed'],r['trading-rule']):r
                             for r in matched.design(spec,base,graphs)}
                rows = access.design(spec,base,graphs)
                self.assertEqual(len(rows),1600)
                self.assertEqual(len({r['run_id'] for r in rows}),1600)
                for row in rows:
                    ref = originals[row['selected-market'],row['model-seed'],row['trading-rule']]
                    self.assertEqual(row['external-access-percent'],100)
                    name = row['scenario'].rsplit('-',1)[0]
                    self.assertEqual(row['sharing-mode'],access.CASES[name]['sharing-mode'])
                    changed = {'point_id','run_id','scenario','block','external-access-percent','sharing-mode','external-mode'}
                    self.assertEqual({k:v for k,v in row.items() if k not in changed},
                                     {k:v for k,v in ref.items() if k not in changed})
                total += len(rows)
        self.assertEqual(total,access.RUNS)


    def test_peer_disabled_plan_counts_only_active_interventions(self):
        spec,base,catalog,_ = study.load(study.DEFAULT)
        plan = plan_peer_disabled.make_plan(spec,base,catalog)
        self.assertEqual(plan['status'],'design_specification')
        self.assertEqual(plan['planned_runs'],715200)
        self.assertEqual(plan['trading_rule'],'Peer first')
        self.assertEqual(plan['by_block']['refill'],478400)
        for size in plan['by_size']:
            for case in size['settings']:
                self.assertNotIn(case['block'],['baseline','cash-tenfold','cash-unlimited','subsidy'])
                self.assertEqual(case['changes']['sharing-mode'],'No sharing')
                self.assertEqual(case['changes']['external-mode'],'External only')
                self.assertEqual(case['changes']['commission-subsidy-percent'],0)


if __name__ == '__main__':
    unittest.main()
