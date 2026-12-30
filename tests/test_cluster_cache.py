import importlib.util
import unittest


HASH_RING_AVAILABLE = importlib.util.find_spec('uhashring') is not None


@unittest.skipUnless(HASH_RING_AVAILABLE, 'install the optional .[cluster] extra')
class DistributedCacheTests(unittest.TestCase):
    worker_names = ('worker-a', 'worker-b', 'worker-c')

    def setUp(self):
        from experiments.cluster.distributed_cache import DistributedCache

        self.cache = DistributedCache(
            worker_names=self.worker_names,
            virtual_nodes=40,
            replicas=1,
            rpc_timeout=0.15,
        )

    def tearDown(self):
        self.cache.close()

    def test_ring_is_deterministic_and_replica_is_distinct(self):
        from experiments.cluster.distributed_cache import WorkerRing

        left = WorkerRing(self.worker_names, virtual_nodes=40)
        right = WorkerRing(reversed(self.worker_names), virtual_nodes=40)
        partitions = [f'cedar-public:partition-{index:05d}' for index in range(500)]

        base_map = left.primary_map(partitions)
        self.assertEqual(base_map, right.primary_map(partitions))
        owners = left.owners(partitions[0], replicas=1)
        self.assertEqual(len(owners), 2)
        self.assertEqual(len(set(owners)), 2)
        self.assertEqual(owners[0], left.primary(partitions[0]))

        expanded = WorkerRing((*self.worker_names, 'worker-d'), virtual_nodes=40)
        expanded_map = expanded.primary_map(partitions)
        remapped = sum(base_map[partition] != expanded_map[partition] for partition in partitions)
        self.assertGreater(remapped, 0)
        self.assertLess(remapped, len(partitions))

    def test_fixture_result_is_replicated_and_next_request_is_a_hit(self):
        partition = 'cedar-public:students'
        self.cache.set_current_version(partition, 'v1')

        fresh = self.cache.complete(partition, 'v1', 'gpu_student')
        owners = self.cache.owners(partition)
        hit = self.cache.complete(partition, 'v1', 'gpu_student')

        self.assertEqual(fresh['cache'], 'fresh')
        self.assertTrue(fresh['stored'], fresh)
        self.assertGreater(fresh['primary_payload_bytes'], 0)
        self.assertEqual(fresh['replica_payload_bytes'], fresh['primary_payload_bytes'])
        self.assertEqual(hit['cache'], 'hit')
        self.assertEqual(fresh['result'], hit['result'])
        self.assertEqual(self.cache.provider.calls, 1)
        self.assertEqual(len(owners), 2)

    def test_lost_ack_never_authorizes_a_partially_confirmed_write(self):
        partition = 'cedar-public:lost-ack'
        self.cache.set_current_version(partition, 'v1')
        primary = self.cache.owners(partition)[0]

        fresh = self.cache.complete(
            partition,
            'v1',
            'gpu_student',
            fault={'worker': primary, 'mode': 'drop_ack'},
        )

        self.assertEqual(fresh['cache'], 'fresh')
        self.assertFalse(fresh['stored'])
        self.assertIsNone(self.cache.lookup(partition, 'v1', 'gpu_student'))
        self.assertEqual(self.cache.provider.calls, 1)

    def test_mid_write_loss_and_stale_rejoin_cannot_serve_old_version(self):
        partition = 'cedar-public:versioned'
        self.cache.set_current_version(partition, 'v1')
        initial = self.cache.complete(partition, 'v1', 'gpu_student')
        primary, replica = self.cache.owners(partition)
        stale_snapshot = self.cache.snapshot_worker(primary)

        self.cache.set_current_version(partition, 'v2')
        failed = self.cache.complete(
            partition,
            'v2',
            'gpu_student',
            fault={'worker': replica, 'mode': 'crash_after_store'},
        )
        self.assertEqual(failed['cache'], 'fresh')
        self.assertFalse(failed['stored'])
        self.assertFalse(self.cache.worker_alive(replica), failed)
        self.assertIsNone(self.cache.lookup(partition, 'v1', 'gpu_student'))
        self.assertIsNone(self.cache.lookup(partition, 'v2', 'gpu_student'))

        recovery_seconds = self.cache.restart_worker(replica, stale_snapshot)
        self.assertGreaterEqual(recovery_seconds, 0)
        self.assertTrue(self.cache.worker_alive(replica))
        self.assertIsNone(self.cache.lookup(partition, 'v1', 'gpu_student'))
        self.assertIsNone(self.cache.lookup(partition, 'v2', 'gpu_student'))

        committed = self.cache.complete(partition, 'v2', 'gpu_student')
        hit = self.cache.complete(partition, 'v2', 'gpu_student')
        self.assertEqual(committed['cache'], 'fresh')
        self.assertTrue(committed['stored'])
        self.assertEqual(hit['cache'], 'hit')
        self.assertEqual(self.cache.provider.calls, 3)


if __name__ == '__main__':
    unittest.main()
