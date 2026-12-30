"""Deterministic SQLite replay for bounded cache eviction policy experiments."""

from dataclasses import dataclass
import math
import sqlite3
from typing import Mapping, Sequence


POLICIES = ('fifo', 'lru', 'lfu', 'utility_per_byte')


@dataclass(frozen=True)
class CacheItem:
    """One representative serialized cache entry and its measured cold cost."""

    item_id: str
    entry_bytes: int
    cold_generation_ms: float


@dataclass(frozen=True)
class TraceRequest:
    """A request identity at a logical trace time in seconds."""

    item_id: str
    at_seconds: float


@dataclass(frozen=True)
class RequestObservation:
    sequence: int
    item_id: str
    outcome: str
    evicted_item_ids: tuple[str, ...]
    bytes_after: int
    cold_generation_ms: float
    eviction_scores_per_byte: tuple[float | None, ...]


@dataclass(frozen=True)
class ReplayResult:
    policy: str
    capacity_bytes: int
    hits: int
    misses: int
    provider_calls: int
    evictions: int
    evicted_bytes: int
    expired_entries: int
    oversized_misses: int
    generation_time_avoided_ms: float
    cold_generation_time_ms: float
    peak_bytes: int
    final_bytes: int
    observations: tuple[RequestObservation, ...]


def _validate(items: Mapping[str, CacheItem], trace: Sequence[TraceRequest], policy: str,
              capacity_bytes: int, ttl_seconds: float, utility_half_life_seconds: float,
              frequency_window: int) -> None:
    if policy not in POLICIES:
        raise ValueError(f'Unknown eviction policy: {policy}')
    if type(capacity_bytes) is not int or capacity_bytes <= 0:
        raise ValueError('capacity_bytes must be a positive integer')
    if not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
        raise ValueError('ttl_seconds must be finite and positive')
    if not math.isfinite(utility_half_life_seconds) or utility_half_life_seconds <= 0:
        raise ValueError('utility_half_life_seconds must be finite and positive')
    if type(frequency_window) is not int or frequency_window <= 0:
        raise ValueError('frequency_window must be a positive integer')
    for key, item in items.items():
        if key != item.item_id or not key:
            raise ValueError('item keys must be nonempty and match item_id')
        if type(item.entry_bytes) is not int or item.entry_bytes <= 0:
            raise ValueError(f'{key}: entry_bytes must be a positive integer')
        if not math.isfinite(item.cold_generation_ms) or item.cold_generation_ms < 0:
            raise ValueError(f'{key}: cold_generation_ms must be finite and nonnegative')
    previous_time = -math.inf
    for request in trace:
        if request.item_id not in items:
            raise ValueError(f'Trace references unknown item: {request.item_id}')
        if not math.isfinite(request.at_seconds) or request.at_seconds < previous_time:
            raise ValueError('Trace times must be finite and nondecreasing')
        previous_time = request.at_seconds


def _bytes_in_cache(db: sqlite3.Connection) -> int:
    return db.execute('SELECT COALESCE(SUM(entry_bytes), 0) FROM cache_entries').fetchone()[0]


def _select_victim(db: sqlite3.Connection, policy: str, *, now: float,
                   utility_half_life_seconds: float) -> tuple[str, float | None]:
    if policy == 'fifo':
        row = db.execute(
            'SELECT item_id FROM cache_entries ORDER BY inserted_sequence, item_id LIMIT 1'
        ).fetchone()
        return row[0], None
    if policy == 'lru':
        row = db.execute(
            'SELECT item_id FROM cache_entries ORDER BY last_access_sequence, item_id LIMIT 1'
        ).fetchone()
        return row[0], None
    if policy == 'lfu':
        row = db.execute(
            'SELECT item_id FROM cache_entries ORDER BY resident_reference_count, item_id LIMIT 1'
        ).fetchone()
        return row[0], None

    # Only completed events in the rolling history table contribute. The current
    # request is added after the lookup/admission decision below.
    prior_total = db.execute('SELECT COUNT(*) FROM request_history').fetchone()[0]
    prior_unique = db.execute('SELECT COUNT(*) FROM seen_items').fetchone()[0]
    denominator = prior_total + prior_unique  # Laplace alpha=1 over known IDs only.
    candidates = db.execute(
        'SELECT item_id, inserted_at, entry_bytes FROM cache_entries ORDER BY item_id'
    ).fetchall()
    for item_id, inserted_at, entry_bytes in candidates:
        prior_count = db.execute(
            'SELECT COUNT(*) FROM request_history WHERE item_id=?', (item_id,)
        ).fetchone()[0]
        probability = (prior_count + 1.0) / denominator if denominator else 1.0
        age = max(0.0, now - inserted_at)
        freshness = math.exp(-math.log(2.0) * age / utility_half_life_seconds)
        db.execute(
            'UPDATE cache_entries SET estimated_reuse_probability=?, freshness_factor=? WHERE item_id=?',
            (probability, freshness, item_id),
        )
    row = db.execute(
        '''SELECT item_id,
                  estimated_reuse_probability * cold_generation_ms * freshness_factor / entry_bytes
           FROM cache_entries
           ORDER BY estimated_reuse_probability * cold_generation_ms * freshness_factor / entry_bytes,
                    item_id
           LIMIT 1'''
    ).fetchone()
    return row[0], row[1]


def replay_trace(items: Mapping[str, CacheItem], trace: Sequence[TraceRequest], *, policy: str,
                 capacity_bytes: int, ttl_seconds: float = 900.0,
                 utility_half_life_seconds: float = 300.0,
                 frequency_window: int = 32) -> ReplayResult:
    """Replay one ordered trace using SQLite ordering and a strict payload cap.

    ``entry_bytes`` is the complete serialized result-record payload, including
    answer, vector and metadata. SQLite indexes/page overhead is intentionally
    outside this experiment's byte budget. The utility policy uses only the
    preceding ``frequency_window`` events and an exponential age-decay factor.
    """
    _validate(items, trace, policy, capacity_bytes, ttl_seconds,
              utility_half_life_seconds, frequency_window)
    db = sqlite3.connect(':memory:')
    db.executescript('''
        CREATE TABLE cache_entries (
            item_id TEXT PRIMARY KEY,
            entry_bytes INTEGER NOT NULL,
            cold_generation_ms REAL NOT NULL,
            inserted_sequence INTEGER NOT NULL,
            last_access_sequence INTEGER NOT NULL,
            resident_reference_count INTEGER NOT NULL,
            inserted_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            estimated_reuse_probability REAL NOT NULL DEFAULT 0,
            freshness_factor REAL NOT NULL DEFAULT 1
        );
        CREATE TABLE request_history (sequence INTEGER PRIMARY KEY, item_id TEXT NOT NULL);
        CREATE TABLE seen_items (item_id TEXT PRIMARY KEY);
    ''')

    hits = misses = provider_calls = evictions = evicted_bytes = expired_entries = 0
    oversized_misses = 0
    generation_time_avoided_ms = cold_generation_time_ms = 0.0
    peak_bytes = 0
    observations: list[RequestObservation] = []
    try:
        for sequence, request in enumerate(trace, start=1):
            now = request.at_seconds
            expired_entries += db.execute(
                'DELETE FROM cache_entries WHERE expires_at <= ?', (now,)
            ).rowcount
            item = items[request.item_id]
            row = db.execute(
                'SELECT cold_generation_ms FROM cache_entries WHERE item_id=?',
                (request.item_id,),
            ).fetchone()
            evicted_ids: list[str] = []
            eviction_scores: list[float | None] = []
            if row is not None:
                hits += 1
                generation_time_avoided_ms += item.cold_generation_ms
                db.execute(
                    '''UPDATE cache_entries
                       SET last_access_sequence=?, resident_reference_count=resident_reference_count+1
                       WHERE item_id=?''',
                    (sequence, request.item_id),
                )
                outcome = 'hit'
            else:
                misses += 1
                provider_calls += 1
                cold_generation_time_ms += item.cold_generation_ms
                if item.entry_bytes > capacity_bytes:
                    oversized_misses += 1
                    outcome = 'miss_oversized'
                else:
                    while _bytes_in_cache(db) + item.entry_bytes > capacity_bytes:
                        victim, score = _select_victim(
                            db, policy, now=now,
                            utility_half_life_seconds=utility_half_life_seconds,
                        )
                        victim_bytes = db.execute(
                            'SELECT entry_bytes FROM cache_entries WHERE item_id=?', (victim,)
                        ).fetchone()[0]
                        db.execute('DELETE FROM cache_entries WHERE item_id=?', (victim,))
                        evictions += 1
                        evicted_bytes += victim_bytes
                        evicted_ids.append(victim)
                        eviction_scores.append(score)
                    db.execute(
                        '''INSERT INTO cache_entries
                           (item_id, entry_bytes, cold_generation_ms, inserted_sequence,
                            last_access_sequence, resident_reference_count, inserted_at, expires_at)
                           VALUES (?, ?, ?, ?, ?, 1, ?, ?)''',
                        (item.item_id, item.entry_bytes, item.cold_generation_ms,
                         sequence, sequence, now, now + ttl_seconds),
                    )
                    outcome = 'miss_stored'
            bytes_after = _bytes_in_cache(db)
            peak_bytes = max(peak_bytes, bytes_after)
            observations.append(RequestObservation(
                sequence=sequence,
                item_id=request.item_id,
                outcome=outcome,
                evicted_item_ids=tuple(evicted_ids),
                bytes_after=bytes_after,
                cold_generation_ms=item.cold_generation_ms,
                eviction_scores_per_byte=tuple(eviction_scores),
            ))
            db.execute('INSERT INTO request_history(sequence, item_id) VALUES (?, ?)',
                       (sequence, request.item_id))
            db.execute('INSERT OR IGNORE INTO seen_items(item_id) VALUES (?)', (request.item_id,))
            db.execute('DELETE FROM request_history WHERE sequence <= ?',
                       (sequence - frequency_window,))
        return ReplayResult(
            policy=policy,
            capacity_bytes=capacity_bytes,
            hits=hits,
            misses=misses,
            provider_calls=provider_calls,
            evictions=evictions,
            evicted_bytes=evicted_bytes,
            expired_entries=expired_entries,
            oversized_misses=oversized_misses,
            generation_time_avoided_ms=round(generation_time_avoided_ms, 6),
            cold_generation_time_ms=round(cold_generation_time_ms, 6),
            peak_bytes=peak_bytes,
            final_bytes=_bytes_in_cache(db),
            observations=tuple(observations),
        )
    finally:
        db.close()
