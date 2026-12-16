import unittest

import parallel_benchmark as bench


class ParallelBenchmarkTests(unittest.TestCase):
    def test_shards_are_disjoint_complete_and_reproducible(self):
        rows = [{'run_id': str(i)} for i in range(31)]
        costs = {str(i): i + 1 for i in range(31)}
        for workers in [1, 2, 4, 8]:
            shards = bench.partition(rows, costs, workers)
            self.assertEqual(shards, bench.partition(rows, costs, workers))
            self.assertTrue(all(shards))
            self.assertEqual(sorted(r['run_id'] for shard in shards for r in shard),
                             sorted(r['run_id'] for r in rows))
            loads = [sum(costs[r['run_id']] for r in shard) for shard in shards]
            self.assertLessEqual(max(loads) - min(loads), max(costs.values()))

    def test_schedule_includes_tail(self):
        self.assertEqual(bench.schedule([10, 8, 6, 4], 2), 14)
        self.assertEqual(bench.schedule([10, 8, 6, 4], 8), 10)

    def test_only_timing_differences_are_accepted(self):
        expected = {'a': {'status': 'ok', 'service_pct': '51.2', 'seconds': '0.5'}}
        bench.verify({'a': expected['a'] | {'seconds': '1.4'}}, expected)
        with self.assertRaises(ValueError):
            bench.verify({'a': expected['a'] | {'service_pct': '51.3'}}, expected)
        with self.assertRaises(ValueError):
            bench.verify({}, expected)
        with self.assertRaises(ValueError):
            bench.verify({'a': expected['a'] | {'status': 'error', 'error': 'failed'}}, expected)


if __name__ == '__main__':
    unittest.main()
