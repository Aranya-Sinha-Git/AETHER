"""Reproduce T14's single-machine cache and ring measurements."""

from __future__ import annotations

import json
import math
import platform
import sys
from importlib.metadata import version as package_version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from experiments.cluster.distributed_cache import DistributedCache, WorkerRing


def main() -> None:
    workers = ('worker-a', 'worker-b', 'worker-c')
    partitions = [f'cedar-public:partition-{index:05d}' for index in range(10_000)]
    old_ring = WorkerRing(workers, virtual_nodes=40)
    expanded_ring = WorkerRing((*workers, 'worker-d'), virtual_nodes=40)
    old_map = old_ring.primary_map(partitions)
    new_map = expanded_ring.primary_map(partitions)
    remapped = sum(old_map[key] != new_map[key] for key in partitions)
    counts = {name: sum(owner == name for owner in old_map.values()) for name in workers}
    average_load = len(partitions) / len(workers)
    load_cv = math.sqrt(sum((value - average_load) ** 2 for value in counts.values())
                        / len(counts)) / average_load

    cache = DistributedCache(worker_names=workers, virtual_nodes=40, replicas=1, rpc_timeout=0.5)
    try:
        exact_partition = 'cedar-public:students'
        cache.set_current_version(exact_partition, 'v1')
        fresh = cache.complete(exact_partition, 'v1', 'gpu_student')
        hit = cache.complete(exact_partition, 'v1', 'gpu_student')
        assert fresh['stored'] and hit['cache'] == 'hit'
        assert fresh['result'] == hit['result']

        lost_ack_partition = 'cedar-public:lost-ack'
        cache.set_current_version(lost_ack_partition, 'v1')
        primary = cache.owners(lost_ack_partition)[0]
        lost_ack = cache.complete(lost_ack_partition, 'v1', 'gpu_student',
                                  fault={'worker': primary, 'mode': 'drop_ack'})
        assert not lost_ack['stored']
        assert cache.lookup(lost_ack_partition, 'v1', 'gpu_student') is None

        versioned_partition = 'cedar-public:versioned'
        cache.set_current_version(versioned_partition, 'v1')
        initial = cache.complete(versioned_partition, 'v1', 'gpu_student')
        stale_worker, failed_replica = cache.owners(versioned_partition)
        stale_snapshot = cache.snapshot_worker(stale_worker)
        cache.set_current_version(versioned_partition, 'v2')
        interrupted = cache.complete(versioned_partition, 'v2', 'gpu_student',
                                     fault={'worker': failed_replica,
                                            'mode': 'crash_after_store'})
        assert initial['stored'] and not interrupted['stored']
        assert not cache.worker_alive(failed_replica)
        assert cache.lookup(versioned_partition, 'v1', 'gpu_student') is None
        assert cache.lookup(versioned_partition, 'v2', 'gpu_student') is None
        recovery_seconds = cache.restart_worker(failed_replica, stale_snapshot)
        assert cache.worker_alive(failed_replica)
        assert cache.lookup(versioned_partition, 'v2', 'gpu_student') is None
        committed = cache.complete(versioned_partition, 'v2', 'gpu_student')
        assert committed['stored']
        assert cache.complete(versioned_partition, 'v2', 'gpu_student')['cache'] == 'hit'

        primary_bytes = fresh['primary_payload_bytes']
        replica_bytes = fresh['replica_payload_bytes']
        evidence = {
            'ticket': 'T14',
            'scope': 'single-machine simulation; one coordinator and three local worker processes',
            'environment': {
                'platform': platform.platform(),
                'python': platform.python_version(),
                'uhashring': package_version('uhashring'),
                'worker_processes': len(workers),
                'virtual_nodes_per_worker': 40,
                'replicas': 1,
                'partition_count': len(partitions),
            },
            'ring': {
                'remapped_count_after_adding_worker': remapped,
                'remapped_fraction': remapped / len(partitions),
                'primary_partition_counts': counts,
                'primary_load_coefficient_of_variation': load_cv,
                'measurement': '10,000 fixed partition identifiers, 40 virtual nodes per worker',
            },
            'cache': {
                'fixture_provider_calls': cache.provider.calls,
                'fresh_request_stored_on_primary_and_replica': fresh['stored'],
                'identical_request_hit': hit['cache'] == 'hit',
                'lost_primary_ack_authorized': lost_ack['stored'],
                'mid_write_replica_loss_authorized': interrupted['stored'],
                'old_version_after_generation_change': 'safe miss',
                'stale_rejoin_current_version': 'safe miss',
                'recovery_seconds_to_ping_ready': recovery_seconds,
                'successful_rewrite_after_recovery': committed['stored'],
                'serialized_primary_payload_bytes': primary_bytes,
                'serialized_replica_payload_bytes': replica_bytes,
                'replication_payload_overhead_ratio': replica_bytes / primary_bytes,
                'overhead_scope': 'serialized record payload only; excludes IPC and process memory overhead',
            },
            'limitations': [
                'The coordinator is a single point of failure.',
                'A hot partition can concentrate work on one primary and its replica.',
                'Workers communicate over local multiprocessing pipes; this is not a multi-host result.',
                'The fixture provider is synthetic and does not measure model inference latency.',
            ],
        }
        path = Path('project/t14-distributed-evidence.json')
        path.write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(evidence, indent=2))
    finally:
        cache.close()


if __name__ == '__main__':
    main()
