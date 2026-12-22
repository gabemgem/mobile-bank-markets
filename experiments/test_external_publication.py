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

    def test_changed_original_metric_is_rejected(self):
        path = self.after/'graphs-pooled-spread.json'
        table = json.loads(path.read_text(encoding='utf-8'))
        table['rows'][0][4] = 3
        self.write(path, table)
        with self.assertRaisesRegex(ValueError, 'Existing exported result changed'):
            self.check()

    def test_wrong_external_gain_is_rejected(self):
        path = self.after/'graphs-pooled-spread.json'
        table = json.loads(path.read_text(encoding='utf-8'))
        table['rows'][0][-1] = 11
        self.write(path, table)
        with self.assertRaisesRegex(ValueError, 'External gain is not paired'):
            self.check()


if __name__ == '__main__':
    unittest.main()
