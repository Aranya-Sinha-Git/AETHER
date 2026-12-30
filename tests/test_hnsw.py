import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from aether.retrieval import EmbeddingRecord, cosine_top_k
from aether.retrieval.faiss_hnsw import FaissHnswSnapshot


FAISS_AVAILABLE = importlib.util.find_spec('faiss') is not None


@unittest.skipUnless(FAISS_AVAILABLE, 'install the optional .[hnsw] extra')
class FaissHnswTests(unittest.TestCase):
    partition = 'cedar-public:v1'
    model_revision = 'minilm-test-r1'

    def records(self, count=100, dimension=32, seed=11):
        rng = np.random.default_rng(seed)
        vectors = rng.normal(size=(count, dimension)).astype(np.float32)
        return [
            EmbeddingRecord(
                stable_id=f'doc-{index:04d}',
                partition=self.partition,
                source_revision='source-v1',
                model_revision=self.model_revision,
                vector=vector,
            )
            for index, vector in enumerate(vectors)
        ]

    @staticmethod
    def revisions(records):
        return {record.stable_id: record.source_revision for record in records}

    def build(self, records, *, ef_search=128):
        return FaissHnswSnapshot(
            records,
            partition=self.partition,
            model_revision=self.model_revision,
            current_source_revisions=self.revisions(records),
            m=16,
            ef_construction=96,
            ef_search=ef_search,
        )

    def test_insert_and_query_match_exact_search_oracle(self):
        records = self.records()
        index = self.build(records[:30])
        index.insert(records[30], current_source_revisions=self.revisions(records))
        query = records[30].vector

        exact = cosine_top_k(
            query,
            records[:31],
            partition=self.partition,
            current_source_revisions=self.revisions(records[:31]),
            model_revision=self.model_revision,
            k=5,
        )
        approximate = index.search(
            query,
            current_source_revisions=self.revisions(records[:31]),
            k=5,
        )

        self.assertEqual([hit.stable_id for hit in approximate], [hit.stable_id for hit in exact])
        self.assertEqual(approximate[0].stable_id, 'doc-0030')
        changed_sources = self.revisions(records[:31])
        changed_sources['doc-0030'] = 'source-v2'
        current_hits = index.search(
            query,
            current_source_revisions=changed_sources,
            k=5,
        )
        self.assertNotIn('doc-0030', [hit.stable_id for hit in current_hits])
        with self.assertRaises(ValueError):
            index.insert(
                EmbeddingRecord('bad-dim', self.partition, 'source-v1', self.model_revision, [1, 2]),
                current_source_revisions={'bad-dim': 'source-v1'},
            )

    def test_delete_rebuild_save_reload_and_stale_revision_filter(self):
        records = self.records(count=50)
        index = self.build(records)
        target = records[0]
        self.assertTrue(index.delete(target.stable_id))
        self.assertFalse(index.delete(target.stable_id))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cedar.faiss'
            index.save(path)
            with patch.object(
                FaissHnswSnapshot,
                '_build',
                side_effect=AssertionError('current snapshot load must retain its serialized graph'),
            ):
                loaded = FaissHnswSnapshot.load(
                    path,
                    partition=self.partition,
                    model_revision=self.model_revision,
                    current_source_revisions=self.revisions(records),
                )
            self.assertEqual(loaded.ef_search, index.ef_search)
            loaded_ids = [
                hit.stable_id
                for hit in loaded.search(
                    target.vector,
                    current_source_revisions=self.revisions(records),
                    k=10,
                )
            ]
            self.assertNotIn(target.stable_id, loaded_ids)
            self.assertEqual(loaded.count, len(records) - 1)

            revised = self.revisions(records)
            revised[records[1].stable_id] = 'source-v2'
            stale_filtered = FaissHnswSnapshot.load(
                path,
                partition=self.partition,
                model_revision=self.model_revision,
                current_source_revisions=revised,
            )
            self.assertEqual(stale_filtered.filtered_stale_count, 1)
            self.assertNotIn(records[1].stable_id, stale_filtered.stable_ids)

    def test_repeated_builds_for_same_seed_return_same_results(self):
        records = self.records(count=400, seed=77)
        left = self.build(records)
        right = self.build(records)
        queries = self.records(count=12, dimension=32, seed=78)
        current = self.revisions(records)

        for query in queries:
            left_ids = [hit.stable_id for hit in left.search(query.vector, current_source_revisions=current, k=10)]
            right_ids = [hit.stable_id for hit in right.search(query.vector, current_source_revisions=current, k=10)]
            self.assertEqual(left_ids, right_ids)

    def test_incompatible_model_and_corrupt_snapshot_fail_clearly(self):
        records = self.records(count=20)
        index = self.build(records)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cedar.faiss'
            index.save(path)
            with self.assertRaisesRegex(ValueError, 'identity or schema'):
                FaissHnswSnapshot.load(
                    path,
                    partition=self.partition,
                    model_revision='other-encoder',
                    current_source_revisions=self.revisions(records),
                )
            bad = Path(directory) / 'corrupt.faiss'
            bad.write_bytes(b'not a FAISS index')
            with self.assertRaisesRegex(ValueError, 'compatible FAISS HNSW'):
                FaissHnswSnapshot.load(
                    bad,
                    partition=self.partition,
                    model_revision=self.model_revision,
                    current_source_revisions=self.revisions(records),
                )


if __name__ == '__main__':
    unittest.main()
