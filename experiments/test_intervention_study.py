import unittest

import intervention_study as study
import run_experiments as h


class InterventionStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.base,cls.catalog,cls.identity = study.load(study.DEFAULT)

    def tearDown(self):
        h.select_model('v1')

    def test_capital_cases_and_aggregator_coverage(self):
        cases = study.scenarios(self.spec,self.base,8)
        self.assertEqual(len(cases),50)
        self.assertEqual(len({c['id'] for c in cases}),len(cases))
        peer = [c for c in cases if c['settings']['trading-rule']=='Peer first']
        self.assertEqual(sum(c['block']=='cash-tenfold' for c in peer),3)
        self.assertEqual(sum(c['block']=='cash-unlimited' for c in peer),3)
        self.assertEqual(sum(c['block']=='spread' for c in peer),1)
        self.assertEqual({c['settings']['aggregator-coverage-count'] for c in peer if c['block']=='aggregator'},{1,2,4,8})

    def test_full_refill_grid_is_valid_and_contains_27_settings(self):
        cases = study.scenarios(self.spec,self.base,24,full=True)
        peer = [c for c in cases if c['settings']['trading-rule']=='Peer first']
        refill = [c for c in peer if c['block']=='refill']
        self.assertEqual(len(refill),26)
        self.assertTrue(all(c['settings']['target-balance-percent']>c['settings']['low-balance-percent'] for c in refill))

    def test_pilot_counts_pairing_and_fixed_demand(self):
        total = 0
        for n in self.spec['pilot']['sizes']:
            selected = study.graphs(self.catalog,'pooled',n,self.spec['pilot']['replicates'])
            rows = study.design(self.spec,self.base,selected,self.spec['pilot']['seeds'],200)
            self.assertTrue(all(r['requests-per-tick']==2*n for r in rows))
            self.assertEqual(len({r['run_id'] for r in rows}),len(rows))
            total += len(rows)*2
        self.assertEqual(total,1872)


if __name__=='__main__':
    unittest.main()
