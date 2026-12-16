import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import run_intervention_pool as pool


class InterventionPoolTests(unittest.TestCase):
    def test_atomic_write_retries_windows_file_lock(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'status.json'
            replace = Path.replace
            calls = []
            def locked_once(temporary, target):
                calls.append(target)
                if len(calls) == 1:
                    raise PermissionError('Windows file sharing lock')
                return replace(temporary, target)
            with patch.object(Path, 'replace', locked_once), patch.object(pool.time, 'sleep'):
                pool.save(path, {'state': 'running'})
            self.assertEqual(len(calls), 2)
            self.assertEqual(json.loads(path.read_text()), {'state': 'running'})

    def test_unavailable_status_file_does_not_stop_workers(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'logs').mkdir()
            jobs = [{'batch': 'one', 'runs': 1, 'estimated_serial_seconds': 1}]
            with patch.object(pool, 'save', side_effect=PermissionError('locked status')):
                state = pool.supervise(jobs, 1, root,
                    lambda job: [sys.executable, '-c', 'pass'],
                    lambda job: None, lambda job: (0, 0), poll_seconds=0.02)
            self.assertEqual(state['state'], 'complete')
            self.assertEqual(state['successful_runs'], 1)

    def test_disjoint_jobs_longest_first_with_bounded_concurrency_and_resume_total(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'logs').mkdir()
            jobs = [{'batch': str(i), 'runs': 1, 'estimated_serial_seconds': i} for i in range(4)]
            started = []
            def command(job):
                started.append(job['batch'])
                return [sys.executable, '-c',
                    'import json,time,sys; from pathlib import Path; start=time.monotonic(); time.sleep(0.2); Path(sys.argv[1]).write_text(json.dumps([start,time.monotonic()]))',
                    str(root / (job['batch'] + '.json'))]
            def verify(job):
                self.assertTrue((root / (job['batch'] + '.json')).exists())
            state = pool.supervise(jobs, 2, root, command, verify, lambda job: (0, 0), poll_seconds=0.02, prior_runs=7)
            self.assertEqual(started, ['3', '2', '1', '0'])
            self.assertEqual(state['successful_runs'], 11)
            self.assertEqual(state['total_runs'], 11)
            self.assertEqual(state['state'], 'complete')
            events = []
            for i in range(4):
                start, end = json.loads((root / f'{i}.json').read_text())
                events.extend([(start, 1), (end, -1)])
            active = peak = 0
            for _, delta in sorted(events):
                active += delta
                peak = max(peak, active)
            self.assertEqual(peak, 2)

    def test_failure_stops_dispatch_and_terminates_other_worker(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'logs').mkdir()
            jobs = [{'batch': str(i), 'runs': 1, 'estimated_serial_seconds': 3-i} for i in range(3)]
            started = []
            def command(job):
                started.append(job['batch'])
                return [sys.executable, '-c', 'import sys; sys.exit(5)' if job['batch'] == '0' else 'import time; time.sleep(30)']
            with self.assertRaisesRegex(RuntimeError, 'exited with code 5'):
                pool.supervise(jobs, 2, root, command, lambda job: None, lambda job: (0, 0), poll_seconds=0.02)
            self.assertEqual(started, ['0', '1'])
            state = json.loads((root / 'status.json').read_text())
            self.assertEqual(state['state'], 'failed')
            self.assertEqual(state['jobs']['1']['state'], 'interrupted')

    def test_progress_ignores_prior_log_and_accounts_for_failed_attempts(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'run.log'
            path.write_text('Finished 300/300; errors=0\n')
            offset = path.stat().st_size
            with path.open('a') as log:
                log.write('Finished 20/100; errors=2\n')
            self.assertEqual(pool.recent_progress(path, offset, 50), (68, 2))

    def test_second_supervisor_is_locked_out(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'pool.lock'
            with pool.exclusive_lock(path):
                with self.assertRaises(OSError):
                    with pool.exclusive_lock(path):
                        self.fail('Concurrent supervisor acquired lock')
            with pool.exclusive_lock(path):
                pass


if __name__ == '__main__':
    unittest.main()
