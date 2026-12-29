"""SQLite exact-result cache with scope generations and non-renewing expiry."""
from contextlib import closing
import hashlib
import json
import sqlite3
import time
import uuid


def fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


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

    @staticmethod
    def _generation(db, scope):
        row = db.execute('SELECT generation FROM generations WHERE scope=?', (scope,)).fetchone()
        return row[0] if row else 0

    def purge_expired(self):
        with closing(self._connect()) as db:
            return db.execute('DELETE FROM entries WHERE expires <= ?', (self.clock(),)).rowcount

    def generation(self, scope):
        with closing(self._connect()) as db:
            return self._generation(db, scope)

    def get(self, scope, key):
        with closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            now = self.clock()
            db.execute('DELETE FROM entries WHERE expires <= ?', (now,))
            row = db.execute("""SELECT e.result FROM entries e LEFT JOIN generations g ON e.scope=g.scope
                WHERE e.scope=? AND e.key=? AND e.generation=COALESCE(g.generation,0) AND e.expires>?""",
                             (scope, key, now)).fetchone()
            if row is None:
                db.commit()
                return None
            record = json.loads(row[0])
            record['reuse_count'] += 1
            db.execute('UPDATE entries SET result=? WHERE scope=? AND key=?', (json.dumps(record), scope, key))
            db.commit()
            return record['result']

    def put_if_current(self, scope, key, generation, result, *, metadata):
        with closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            if self._generation(db, scope) != generation:
                db.rollback()
                return False
            now = self.clock()
            db.execute('DELETE FROM entries WHERE expires <= ?', (now,))
            record = {'id': uuid.uuid4().hex, 'scope': scope, 'exact_fingerprint': key,
                      'generation': generation, 'created': now, 'expires': now + self.ttl,
                      'reuse_count': 0, 'result': result, **metadata}
            encoded = json.dumps(record, ensure_ascii=False)
            record['byte_cost'] = len(encoded.encode('utf-8'))
            # Include the serialized byte_cost field itself in the final count.
            while True:
                actual = len(json.dumps(record, ensure_ascii=False).encode('utf-8'))
                if actual == record['byte_cost']:
                    break
                record['byte_cost'] = actual
            db.execute('INSERT OR REPLACE INTO entries VALUES (?, ?, ?, ?, ?)',
                       (scope, key, generation, now + self.ttl, json.dumps(record, ensure_ascii=False)))
            db.commit()
            return True

    def clear(self, scope):
        with closing(self._connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            generation = self._generation(db, scope) + 1
            count = db.execute('DELETE FROM entries WHERE scope=?', (scope,)).rowcount
            db.execute('INSERT OR REPLACE INTO generations VALUES (?, ?)', (scope, generation))
            db.commit()
            return count
