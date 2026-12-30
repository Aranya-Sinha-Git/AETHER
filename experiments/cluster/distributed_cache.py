"""A small, single-machine distributed-cache experiment.

The coordinator owns generations and commit authority. Workers only store opaque
records; a worker's bytes never become a hit until both configured owners have
acknowledged the same write and the coordinator has recorded its digest.
"""

from __future__ import annotations

import asyncio
import hashlib
import multiprocessing
import os
import pickle
import time
from dataclasses import dataclass
from typing import Any

from uhashring import HashRing


def _worker_main(connection, initial_records: dict[str, dict[str, Any]]) -> None:
    records = initial_records
    while True:
        try:
            request_id, operation, payload = connection.recv()
        except (EOFError, OSError):
            return
        if operation == 'stop':
            return
        if operation == 'ping':
            response = True
        elif operation == 'get':
            response = records.get(payload)
        elif operation == 'snapshot':
            response = records.copy()
        elif operation == 'put':
            key, record, fault_mode = payload
            records[key] = record
            if fault_mode == 'crash_after_store':
                os._exit(70)
            if fault_mode == 'drop_ack':
                continue
            response = True
        else:
            response = {'error': 'unknown operation'}
        try:
            connection.send((request_id, response))
        except (BrokenPipeError, EOFError, OSError):
            return


class WorkerRing:
    """Stable-name wrapper over the packaged uhashring implementation."""

    def __init__(self, worker_names, *, virtual_nodes: int = 40):
        supplied_names = tuple(worker_names)
        names = tuple(sorted(set(supplied_names)))
        if len(names) < 2:
            raise ValueError('at least two distinct workers are required')
        if len(names) != len(supplied_names):
            raise ValueError('worker names must be unique')
        if virtual_nodes < 1:
            raise ValueError('virtual_nodes must be positive')
        self.worker_names = names
        self.virtual_nodes = virtual_nodes
        self._ring = HashRing(nodes=list(names), vnodes=virtual_nodes)

    def primary(self, partition: str) -> str:
        return self._ring.get_node(partition)

    def owners(self, partition: str, *, replicas: int = 1) -> tuple[str, ...]:
        if replicas < 0 or replicas >= len(self.worker_names):
            raise ValueError('replicas must be between zero and worker count minus one')
        nodes = self._ring.range(partition, size=replicas + 1, unique=True)
        return tuple(node['nodename'] for node in nodes)

    def primary_map(self, partitions) -> dict[str, str]:
        return {partition: self.primary(partition) for partition in partitions}


@dataclass
class _Worker:
    process: multiprocessing.Process
    connection: Any
    next_request_id: int = 0


class DistributedCache:
    """Coordinator plus local worker processes, with safe-miss semantics."""

    def __init__(self, *, worker_names, virtual_nodes=40, replicas=1, rpc_timeout=0.5):
        names = tuple(worker_names)
        self.ring = WorkerRing(names, virtual_nodes=virtual_nodes)
        if replicas < 0 or replicas >= len(names):
            raise ValueError('replicas must be between zero and worker count minus one')
        if rpc_timeout <= 0:
            raise ValueError('rpc_timeout must be positive')
        self.replicas = replicas
        self.rpc_timeout = rpc_timeout
        self._context = multiprocessing.get_context('spawn')
        self._workers: dict[str, _Worker] = {}
        self._versions: dict[str, str] = {}
        self._generations: dict[str, int] = {}
        self._committed: dict[str, tuple[int, str, str]] = {}
        self.provider_calls = 0
        from aether.providers.fixture import FixtureProvider
        self.provider = FixtureProvider()
        for name in self.ring.worker_names:
            self._start_worker(name, {})

    def _start_worker(self, name: str, records: dict[str, dict[str, Any]]) -> None:
        parent, child = self._context.Pipe(duplex=True)
        process = self._context.Process(target=_worker_main, args=(child, records), name=f'aether-{name}')
        process.daemon = True
        process.start()
        child.close()
        self._workers[name] = _Worker(process, parent)
        ready, _ = self._rpc(name, 'ping', timeout=max(5.0, self.rpc_timeout))
        if not ready:
            process.terminate()
            process.join(timeout=1)
            raise RuntimeError(f'worker {name} failed to start')

    def owners(self, partition: str) -> tuple[str, ...]:
        return self.ring.owners(partition, replicas=self.replicas)

    def set_current_version(self, partition: str, version: str) -> int:
        previous = self._versions.get(partition)
        if previous != version:
            generation = self._generations.get(partition, 0) + 1
            self._versions[partition] = version
            self._generations[partition] = generation
            return generation
        return self._generations[partition]

    @staticmethod
    def _key(partition: str, version: str, rule_id: str, question_type: str) -> str:
        value = '\0'.join((partition, version, rule_id, question_type)).encode('utf-8')
        return hashlib.sha256(value).hexdigest()

    def _rpc(self, worker_name: str, operation: str, payload=None, *, fault_mode=None, timeout=None):
        worker = self._workers.get(worker_name)
        if worker is None or not worker.process.is_alive():
            return False, None
        worker.next_request_id += 1
        request_id = worker.next_request_id
        if operation == 'put':
            payload = (payload[0], payload[1], fault_mode)
        try:
            worker.connection.send((request_id, operation, payload))
        except (BrokenPipeError, EOFError, OSError):
            return False, None
        deadline = time.monotonic() + (self.rpc_timeout if timeout is None else timeout)
        while time.monotonic() < deadline:
            try:
                if not worker.connection.poll(max(0, deadline - time.monotonic())):
                    return False, None
                received_id, result = worker.connection.recv()
            except (BrokenPipeError, EOFError, OSError):
                return False, None
            if received_id == request_id:
                return True, result
        return False, None

    def lookup(self, partition: str, version: str, rule_id: str, question_type='direct'):
        if self._versions.get(partition) != version:
            return None
        generation = self._generations[partition]
        key = self._key(partition, version, rule_id, question_type)
        committed = self._committed.get(key)
        if committed is None or committed[:2] != (generation, version):
            return None
        expected_digest = committed[2]
        for worker_name in self.owners(partition):
            ok, record = self._rpc(worker_name, 'get', key)
            if not ok or not isinstance(record, dict):
                continue
            if (record.get('generation') != generation or record.get('version') != version
                    or record.get('partition') != partition):
                continue
            digest = hashlib.sha256(pickle.dumps(record, protocol=5)).hexdigest()
            if digest == expected_digest:
                return record['result']
        return None

    def complete(self, partition: str, version: str, rule_id: str, question_type='direct', *, fault=None):
        cached = self.lookup(partition, version, rule_id, question_type)
        if cached is not None:
            return {'cache': 'hit', 'stored': True, 'result': cached}

        result = asyncio.run(self.provider.complete(version, rule_id, question_type))
        self.provider_calls = self.provider.calls
        current = self._versions.get(partition) == version
        if not current:
            return {'cache': 'fresh', 'stored': False, 'result': result,
                    'primary_payload_bytes': 0, 'replica_payload_bytes': 0}
        generation = self._generations[partition]
        key = self._key(partition, version, rule_id, question_type)
        record = {'partition': partition, 'version': version, 'generation': generation,
                  'rule_id': rule_id, 'question_type': question_type, 'result': result}
        digest = hashlib.sha256(pickle.dumps(record, protocol=5)).hexdigest()
        record_bytes = len(pickle.dumps(record, protocol=5))
        fault = fault or {}
        acknowledgements = []
        for worker_name in self.owners(partition):
            mode = fault.get('mode') if fault.get('worker') == worker_name else None
            ok, ack = self._rpc(worker_name, 'put', (key, record), fault_mode=mode)
            if ok and ack is True:
                acknowledgements.append(worker_name)
            else:
                return {'cache': 'fresh', 'stored': False, 'result': result,
                        'primary_payload_bytes': record_bytes if acknowledgements else 0,
                        'replica_payload_bytes': 0}
        if self._versions.get(partition) != version or self._generations.get(partition) != generation:
            return {'cache': 'fresh', 'stored': False, 'result': result,
                    'primary_payload_bytes': record_bytes, 'replica_payload_bytes': record_bytes}
        self._committed[key] = (generation, version, digest)
        return {'cache': 'fresh', 'stored': True, 'result': result,
                'primary_payload_bytes': record_bytes,
                'replica_payload_bytes': record_bytes * self.replicas}

    def snapshot_worker(self, worker_name: str) -> dict[str, dict[str, Any]]:
        ok, snapshot = self._rpc(worker_name, 'snapshot')
        if not ok or not isinstance(snapshot, dict):
            raise RuntimeError(f'worker {worker_name} is unavailable')
        return snapshot

    def worker_alive(self, worker_name: str) -> bool:
        worker = self._workers.get(worker_name)
        if worker is not None:
            worker.process.join(timeout=0.1)
        return bool(worker and worker.process.is_alive())

    def restart_worker(self, worker_name: str, snapshot: dict[str, dict[str, Any]]) -> float:
        worker = self._workers.get(worker_name)
        if worker is None:
            raise KeyError(worker_name)
        worker.process.join(timeout=0.1)
        if worker.process.is_alive():
            worker.process.terminate()
            worker.process.join(timeout=1)
        try:
            worker.connection.close()
        except OSError:
            pass
        started = time.perf_counter()
        self._start_worker(worker_name, snapshot.copy())
        ok, _ = self._rpc(worker_name, 'ping')
        if not ok:
            raise RuntimeError(f'worker {worker_name} failed to recover')
        return time.perf_counter() - started

    def close(self) -> None:
        for worker in self._workers.values():
            if worker.process.is_alive():
                try:
                    worker.next_request_id += 1
                    worker.connection.send((worker.next_request_id, 'stop', None))
                except (BrokenPipeError, EOFError, OSError):
                    pass
        for worker in self._workers.values():
            worker.process.join(timeout=1)
            if worker.process.is_alive():
                worker.process.terminate()
                worker.process.join(timeout=1)
            try:
                worker.connection.close()
            except OSError:
                pass
