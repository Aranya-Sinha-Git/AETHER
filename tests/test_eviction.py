import unittest

from aether.eviction import CacheItem, TraceRequest, replay_trace


class EvictionReplayTests(unittest.TestCase):
    def test_lru_keeps_recent_entry_while_fifo_keeps_oldest_insertion(self):
        items = {
            key: CacheItem(key, entry_bytes=5, cold_generation_ms=100.0)
            for key in ('a', 'b', 'c')
        }
        trace = [
            TraceRequest('a', 0),
            TraceRequest('b', 1),
            TraceRequest('a', 2),
            TraceRequest('c', 3),
            TraceRequest('a', 4),
        ]

        fifo = replay_trace(items, trace, policy='fifo', capacity_bytes=10)
        lru = replay_trace(items, trace, policy='lru', capacity_bytes=10)

        self.assertEqual((fifo.hits, lru.hits), (1, 2))
        self.assertEqual((fifo.evictions, lru.evictions), (2, 1))
        self.assertLessEqual(fifo.peak_bytes, 10)
        self.assertLessEqual(lru.peak_bytes, 10)

    def test_utility_per_byte_keeps_rare_expensive_entry_over_frequent_cheap(self):
        items = {
            'rare-expensive': CacheItem('rare-expensive', 5, 1000.0),
            'frequent-cheap': CacheItem('frequent-cheap', 5, 100.0),
            'new': CacheItem('new', 5, 100.0),
        }
        trace = [
            TraceRequest('rare-expensive', 0),
            TraceRequest('frequent-cheap', 1),
            TraceRequest('frequent-cheap', 2),
            TraceRequest('frequent-cheap', 3),
            TraceRequest('frequent-cheap', 4),
            TraceRequest('new', 5),
            TraceRequest('rare-expensive', 6),
        ]

        utility = replay_trace(items, trace, policy='utility_per_byte', capacity_bytes=10)
        lfu = replay_trace(items, trace, policy='lfu', capacity_bytes=10)

        self.assertEqual(utility.hits, 4)
        self.assertEqual(lfu.hits, 3)
        self.assertGreater(utility.generation_time_avoided_ms, lfu.generation_time_avoided_ms)

    def test_oversized_entries_are_skipped_and_hard_byte_cap_holds(self):
        items = {
            'a': CacheItem('a', 6, 100.0),
            'b': CacheItem('b', 5, 200.0),
            'oversized': CacheItem('oversized', 11, 300.0),
        }
        trace = [
            TraceRequest('a', 0),
            TraceRequest('b', 1),
            TraceRequest('oversized', 2),
        ]

        result = replay_trace(items, trace, policy='fifo', capacity_bytes=10)

        self.assertEqual(result.oversized_misses, 1)
        self.assertEqual(result.evictions, 1)
        self.assertEqual(result.hits, 0)
        self.assertLessEqual(result.peak_bytes, 10)
        self.assertLessEqual(result.final_bytes, 10)

    def test_expired_rows_are_removed_before_lookup(self):
        item = {'a': CacheItem('a', 5, 100.0)}
        result = replay_trace(
            item,
            [TraceRequest('a', 0), TraceRequest('a', 5)],
            policy='lru',
            capacity_bytes=5,
            ttl_seconds=5,
        )

        self.assertEqual(result.hits, 0)
        self.assertEqual(result.expired_entries, 1)
        self.assertEqual(result.provider_calls, 2)

    def test_utility_ties_are_stable_and_do_not_use_future_requests(self):
        items = {
            key: CacheItem(key, entry_bytes=5, cold_generation_ms=100.0)
            for key in ('a', 'b', 'c')
        }
        prefix = [TraceRequest('a', 0), TraceRequest('b', 0), TraceRequest('c', 1)]
        extended = prefix + [TraceRequest('a', 2), TraceRequest('a', 3)]

        first = replay_trace(items, prefix, policy='utility_per_byte', capacity_bytes=10)
        second = replay_trace(items, extended, policy='utility_per_byte', capacity_bytes=10)
        repeated = replay_trace(items, prefix, policy='utility_per_byte', capacity_bytes=10)

        self.assertEqual(first.observations, repeated.observations)
        self.assertEqual(first.observations[-1].evicted_item_ids, ('a',))
        self.assertEqual(first.observations, second.observations[:len(prefix)])

    def test_replay_and_policy_validation(self):
        item = {'a': CacheItem('a', 5, 100.0)}
        with self.assertRaises(ValueError):
            replay_trace(item, [], policy='random', capacity_bytes=5)
        with self.assertRaises(ValueError):
            replay_trace(item, [TraceRequest('missing', 0)], policy='fifo', capacity_bytes=5)
        with self.assertRaises(ValueError):
            replay_trace(item, [TraceRequest('a', 1), TraceRequest('a', 0)], policy='fifo', capacity_bytes=5)


if __name__ == '__main__':
    unittest.main()
