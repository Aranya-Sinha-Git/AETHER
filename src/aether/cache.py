"""SQLite exact-result cache with scope generations and non-renewing expiry."""
from contextlib import closing, contextmanager, nullcontext
import hashlib
import json
import sqlite3
import time
import uuid


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


class CacheRecordError(Exception):
    """A stored record cannot safely be replayed."""


def _decode_record(raw, scope, key, generation, expires):
    try:
        record = json.loads(raw)
    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        raise CacheRecordError('Invalid cache record') from exc
    if not isinstance(record, dict):
        raise CacheRecordError('Invalid cache record')
    try:
        checksum = fingerprint({k: v for k, v in record.items() if k != 'checksum'})
    except (ValueError, TypeError) as exc:
        raise CacheRecordError('Invalid cache record') from exc
    if record.get('checksum') != checksum:
        raise CacheRecordError('Invalid cache record')
    result = record.get('result')
    count = record.get('reuse_count')
    if (record.get('scope') != scope or record.get('exact_fingerprint') != key
            or record.get('generation') != generation or record.get('expires') != expires
            or type(count) is not int or count < 0 or not isinstance(result, dict)
            or not isinstance(result.get('text'), str) or result.get('finish_reason') != 'stop'
            or any(type(result.get(field)) is not int or result[field] < 0
                   for field in ('prompt_tokens', 'completion_tokens'))):
        raise CacheRecordError('Invalid cache record')
    return record


def _encode_record(record):
    # The checksum detects accidental corruption, not a malicious local writer.
    # Include its fixed-length encoding when computing the serialized byte cost.
    record['byte_cost'] = 0
    while True:
        record['checksum'] = fingerprint({k: v for k, v in record.items() if k != 'checksum'})
        encoded = json.dumps(record, ensure_ascii=False)
        size = len(encoded.encode('utf-8'))
        if size == record['byte_cost']:
            return encoded
        record['byte_cost'] = size


class ExactCache:
    def __init__(self, path, *, clock=time.time, ttl=900):
        if ttl <= 0:
            raise ValueError('ttl must be positive')
        self.path = str(path)
        self.clock = clock
        self.ttl = ttl
        with closing(self._connect()) as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS generations (scope TEXT PRIMARY KEY, generation INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS entries (scope TEXT NOT NULL, key TEXT NOT NULL, generation INTEGER NOT NULL,
                expires REAL NOT NULL, result TEXT NOT NULL, PRIMARY KEY(scope, key));''')

    def _connect(self):
        return sqlite3.connect(self.path, timeout=2, isolation_level=None)

    @contextmanager
    def _publication_guard(self):
        # This separate SQLite lock is shared across processes and remains held
        # after the data commit until late-write cleanup has completed. Every
        # cache reader/writer must take it; direct SQL readers are unsupported.
        with closing(sqlite3.connect(self.path + '.guard', timeout=2, isolation_level=None)) as guard:
            guard.execute('BEGIN IMMEDIATE')
            try:
                yield
            finally:
                guard.rollback()

    @staticmethod
    def _generation(db, scope):
        row = db.execute('SELECT generation FROM generations WHERE scope=?', (scope,)).fetchone()
        return row[0] if row else 0

    def purge_expired(self):
        with self._publication_guard(), closing(self._connect()) as db:
            return db.execute('DELETE FROM entries WHERE expires <= ?', (self.clock(),)).rowcount

    def generation(self, scope):
        with closing(self._connect()) as db:
            return self._generation(db, scope)

    def get(self, scope, key):
        with self._publication_guard(), closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            now = self.clock()
            db.execute('DELETE FROM entries WHERE expires <= ?', (now,))
            row = db.execute("""SELECT e.result, e.generation, e.expires FROM entries e LEFT JOIN generations g ON e.scope=g.scope
                WHERE e.scope=? AND e.key=? AND e.generation=COALESCE(g.generation,0) AND e.expires>?""",
                             (scope, key, now)).fetchone()
            if row is None:
                db.commit()
                return None
            try:
                record = _decode_record(row[0], scope, key, row[1], row[2])
            except CacheRecordError:
                db.execute('DELETE FROM entries WHERE scope=? AND key=?', (scope, key))
                db.commit()
                raise
            # Validation itself can be slow; never replay past the expiry boundary.
            if row[2] <= self.clock():
                db.execute('DELETE FROM entries WHERE scope=? AND key=?', (scope, key))
                db.commit()
                return None
            record['reuse_count'] += 1
            db.execute('UPDATE entries SET result=? WHERE scope=? AND key=?', (_encode_record(record), scope, key))
            db.commit()
            # Encoding and the transaction commit may cross the TTL boundary.
            if row[2] <= self.clock():
                return None
            return record['result']

    def semantic_candidates(self, scope, generation, partition_fingerprint, model_revision):
        """Return current originals carrying vectors for one semantic partition.

        The exact key and stored question remain authoritative identifiers. Rows
        without a vector from this encoder revision are safe misses.
        """
        with self._publication_guard(), closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            now = self.clock()
            rows = db.execute(
                '''SELECT key, result, generation, expires FROM entries
                   WHERE scope=? AND generation=? AND expires>? ORDER BY key''',
                (scope, generation, now),
            ).fetchall()
            candidates = []
            for key, raw, row_generation, expires in rows:
                try:
                    record = _decode_record(raw, scope, key, row_generation, expires)
                except CacheRecordError:
                    db.execute('DELETE FROM entries WHERE scope=? AND key=?', (scope, key))
                    continue
                if (
                    record.get('partition_fingerprint') != partition_fingerprint
                    or record.get('embedding_model_revision') != model_revision
                    or not isinstance(record.get('question'), str)
                    or not isinstance(record.get('embedding'), list)
                    or expires <= self.clock()
                ):
                    continue
                candidates.append({
                    'key': key,
                    'generation': row_generation,
                    'expires': expires,
                    'question': record['question'],
                    'source_revision': record.get('corpus_digest'),
                    'embedding_model_revision': record['embedding_model_revision'],
                    'embedding': record['embedding'],
                    'result': record['result'],
                })
            db.commit()
            return candidates

    def is_current(self, scope, key, generation, expected, *, _guarded=False):
        """Validate a shared result without counting it as a cache hit."""
        guard = nullcontext() if _guarded else self._publication_guard()
        with guard, closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("""SELECT e.result, e.generation, e.expires FROM entries e
                LEFT JOIN generations g ON e.scope=g.scope
                WHERE e.scope=? AND e.key=? AND e.generation=?
                AND e.generation=COALESCE(g.generation,0) AND e.expires>?""",
                             (scope, key, generation, self.clock())).fetchone()
            if row is None:
                db.commit()
                return False
            record = _decode_record(row[0], scope, key, row[1], row[2])
            # JSON stores tuples as lists, so compare canonical JSON representations.
            matches = json.dumps(record['result'], sort_keys=True) == json.dumps(expected, sort_keys=True)
            current = matches and row[2] > self.clock()
            db.commit()
            return current and row[2] > self.clock()

    def authorize_replay(self, scope, key, generation, expected, source_check):
        """Authorize source and store state at one guarded linearization point.

        No inference runs under the guard. A clear cannot commit between the
        source check and the final generation/expiry query.
        """
        with self._publication_guard():
            if not self.is_current(scope, key, generation, expected, _guarded=True):
                return False
            with closing(self._connect()) as db:
                row = db.execute("""SELECT e.expires FROM entries e
                    LEFT JOIN generations g ON e.scope=g.scope
                    WHERE e.scope=? AND e.key=? AND e.generation=?
                    AND e.generation=COALESCE(g.generation,0)""",
                                 (scope, key, generation)).fetchone()
            if row is None:
                return False
            # The final source check is the last slow operation; while the guard
            # is held, a clear cannot change the generation before this clock check.
            source_check()
            return row[0] > self.clock()

    def put_if_current(self, scope, key, generation, result, *, metadata, deadline=None):
        with self._publication_guard(), closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            if self._generation(db, scope) != generation or (deadline is not None and time.monotonic() >= deadline):
                db.rollback()
                return False
            now = self.clock()
            db.execute('DELETE FROM entries WHERE expires <= ?', (now,))
            record = {'id': uuid.uuid4().hex, 'scope': scope, 'exact_fingerprint': key,
                      'generation': generation, 'created': now, 'expires': now + self.ttl,
                      'reuse_count': 0, 'result': result, **metadata}
            encoded = _encode_record(record)
            db.execute('INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?, ?)',
                       (scope, key, generation, now + self.ttl, encoded))
            if deadline is not None and time.monotonic() >= deadline:
                db.rollback()
                return False
            db.commit()
            if deadline is not None and time.monotonic() >= deadline:
                # Delete only this write if the commit itself consumed the deadline.
                db.execute('DELETE FROM entries WHERE scope=? AND key=? AND generation=? AND result=?',
                           (scope, key, generation, encoded))
                return False
            return True

    def clear(self, scope, *, deadline=None):
        with self._publication_guard(), closing(self._connect()) as db:
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError('cache clear deadline exceeded')
            db.execute('BEGIN IMMEDIATE')
            generation = self._generation(db, scope) + 1
            count = db.execute('DELETE FROM entries WHERE scope=?', (scope,)).rowcount
            db.execute('INSERT OR REPLACE INTO generations VALUES (?, ?)', (scope, generation))
            if deadline is not None and time.monotonic() >= deadline:
                db.rollback()
                raise TimeoutError('cache clear deadline exceeded')
            db.commit()
            return count
