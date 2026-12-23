"""Check that the automatic export refuses changed outcomes or unpaired gains."""
import json
from pathlib import Path
import tempfile
import unittest

import publish_external_controls as publisher


class ExternalPublication(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.before = Path(self.folder.name)/'before'
        self.after = Path(self.folder.name)/'after'
        self.before.mkdir()
        self.after.mkdir()
        for family in ['pooled', 'corrected_hub']:
            self.write(self.after/f'graphs-{family}-external.json',
                       {'fields': ['graph', 'scenario', 'rule', 'service', 'gain_external'],
                        'rows': [['g', 'external', 'peer', 40, 0]]})
        old = {'fields': ['graph', 'scenario', 'rule', 'service', 'gain_rule'],
               'rows': [['g', 'spread', 'peer', 50, 2]]}
        self.write(self.before/'graphs-pooled-spread.json', old)
        self.write(self.after/'graphs-pooled-spread.json',
                   {'fields': old['fields']+['gain_external'], 'rows': [old['rows'][0]+[10]]})
        self.write(self.after/'metadata.json', {'runs': 14, 'external_control_runs': 4})

    def write(self, path, value):
        path.write_text(json.dumps(value), encoding='utf-8')

    def check(self):
        publisher.verify(self.before, self.after, intervention_runs=10, control_runs=4)

    def test_unchanged_results_with_paired_new_reference_pass(self):
        self.check()

    def test_subsidy_extension_has_a_separate_verified_count(self):
        self.write(self.after/'metadata.json', {'runs': 20, 'external_control_runs': 4, 'subsidy_runs': 6})
        publisher.verify(self.before, self.after, intervention_runs=10, control_runs=4, subsidy_runs=6)
        with self.assertRaisesRegex(ValueError, 'Incorrect final run count'):
            publisher.verify(self.before, self.after, intervention_runs=10, control_runs=4)

    def test_universal_reference_gains_and_counts_are_verified(self):
        for family in ['pooled', 'corrected_hub']:
            path = self.after/f'graphs-{family}-external.json'
            table = json.loads(path.read_text(encoding='utf-8'))
            table['fields'].append('gain_universal'); table['rows'][0].append(-2)
            self.write(path, table)
            self.write(self.after/f'graphs-{family}-access100.json', {
                'fields': ['graph','scenario','rule','service','gain_external','gain_universal'],
                'rows': [['g','access100-external','peer',42,2,0], ['g','access100-sharing','peer',45,5,3]]})
        path = self.after/'graphs-pooled-spread.json'
        table = json.loads(path.read_text(encoding='utf-8'))
        table['fields'].append('gain_universal'); table['rows'][0].append(8)
        self.write(path, table)
        self.write(self.after/'metadata.json', {'runs':22,'external_control_runs':8,'universal_access_runs':8})
        publisher.verify(self.before,self.after,intervention_runs=10,control_runs=4,access_runs=8)
        table['rows'][0][-1] = 9
        self.write(path, table)
        with self.assertRaisesRegex(ValueError, 'Universal-access gain is not paired'):
            publisher.verify(self.before,self.after,intervention_runs=10,control_runs=4,access_runs=8)

    def test_changed_original_metric_is_rejected(self):
        path = self.after/'graphs-pooled-spread.json'
        table = json.loads(path.read_text(encoding='utf-8'))
        table['rows'][0][4] = 3
        self.write(path, table)
        with self.assertRaisesRegex(ValueError, 'Existing exported result changed'):
            self.check()

    def test_peer_disabled_views_reuse_the_same_outcomes_and_seeds(self):
        fields=['graph','scenario','rule','service','gain_rule','gain_external','peer_trades','subsidy']
        path=self.after/'graphs-pooled-off-spread.json'
        self.write(path,{'fields':fields,'rows':[
            ['g','off-spread','peer',48,3,8,0,0],['g','off-spread','timed',48,1,8,0,0]]})
        self.write(self.after/'seeds-pooled-off-spread.json',{'fields':['n','scenario','rule','graphs','values'],
            'rows':[[2,'off-spread','peer',1,[47,49]],[2,'off-spread','timed',1,[47,49]]]})
        publisher.verify_off_reuse(self.after)
        table=json.loads(path.read_text());table['rows'][1][3]=49
        self.write(path,table)
        with self.assertRaisesRegex(ValueError,'routing views differ'):
            publisher.verify_off_reuse(self.after)

    def test_wrong_external_gain_is_rejected(self):
        path = self.after/'graphs-pooled-spread.json'
        table = json.loads(path.read_text(encoding='utf-8'))
        table['rows'][0][-1] = 11
        self.write(path, table)
        with self.assertRaisesRegex(ValueError, 'External gain is not paired'):
            self.check()


if __name__ == '__main__':
    unittest.main()
