import unittest

import numpy as np

from aether.retrieval import EmbeddingRecord, cosine_top_k


class CosineSearchTest(unittest.TestCase):
    def row(self, stable_id, vector, *, partition="tenant-a", source_revision="doc-v1", model_revision="embed-v1"):
        return EmbeddingRecord(stable_id, partition, source_revision, model_revision, vector)

    def search(self, query, rows, *, partition="tenant-a", current=None, model_revision="embed-v1", k=5):
        if current is None:
            current = {row.stable_id: row.source_revision for row in rows}
        return cosine_top_k(
            query,
            rows,
            partition=partition,
            current_source_revisions=current,
            model_revision=model_revision,
            k=k,
        )

    def test_identical_orthogonal_and_opposite_vectors_score_one_zero_minus_one(self):
        rows = [
            self.row("same", [1, 0, 0]),
            self.row("orthogonal", [0, 1, 0]),
            self.row("opposite", [-1, 0, 0]),
        ]
        hits = self.search([1, 0, 0], rows)
        self.assertEqual([hit.stable_id for hit in hits], ["same", "orthogonal", "opposite"])
        np.testing.assert_allclose([hit.score for hit in hits], [1, 0, -1], atol=1e-12)

    def test_ties_use_stable_id_and_small_partition_returns_only_available_rows(self):
        rows = [self.row("z", [1, 0]), self.row("b", [1, 0]), self.row("a", [1, 0])]
        self.assertEqual([hit.stable_id for hit in self.search([1, 0], rows, k=2)], ["a", "b"])
        self.assertEqual(len(self.search([1, 0], rows[:1], k=5)), 1)

    def test_partition_source_and_embedding_revision_filters_apply_before_ranking(self):
        rows = [
            self.row("allowed", [1, 0]),
            self.row("other-partition", [1, 0], partition="tenant-b"),
            self.row("stale-source", [1, 0], source_revision="doc-v0"),
            self.row("old-embedding", [1, 0], model_revision="embed-v0"),
        ]
        hits = self.search([1, 0], rows, current={"allowed": "doc-v1", "stale-source": "doc-v1"})
        self.assertEqual([hit.stable_id for hit in hits], ["allowed"])
        self.assertEqual(self.search([1, 0], rows, model_revision="embed-v2"), [])

    def test_invalid_query_vectors_are_rejected(self):
        rows = [self.row("candidate", [1, 0])]
        for query in ([], [[1, 0]], [0, 0], [1, np.nan], [1, np.inf]):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.search(query, rows)

    def test_invalid_current_candidate_vectors_are_rejected(self):
        invalid = ([0, 0], [1], [1, np.nan], [1, np.inf], [[1, 0]], [1 + 2j, 0], ["1", "0"])
        for vector in invalid:
            with self.subTest(vector=vector), self.assertRaises(ValueError):
                self.search([1, 0], [self.row("candidate", vector)])

    def test_embedding_identity_fields_must_be_nonempty_strings(self):
        with self.assertRaises(ValueError):
            EmbeddingRecord("", "tenant-a", "doc-v1", "embed-v1", [1, 0])
        with self.assertRaises(ValueError):
            EmbeddingRecord("candidate", 7, "doc-v1", "embed-v1", [1, 0])

    def test_stale_invalid_vector_is_ignored_and_invalid_k_is_rejected(self):
        stale = self.row("stale", [0, 0], source_revision="doc-v0")
        self.assertEqual(self.search([1, 0], [stale], current={"stale": "doc-v1"}), [])
        rows = [self.row("candidate", [1, 0])]
        for k in (0, 6):
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.search([1, 0], rows, k=k)

    def test_duplicate_current_ids_are_rejected(self):
        rows = [self.row("duplicate", [1, 0]), self.row("duplicate", [0, 1])]
        with self.assertRaises(ValueError):
            self.search([1, 0], rows)


if __name__ == "__main__":
    unittest.main()
