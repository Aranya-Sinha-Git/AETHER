import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from aether.cache import ExactCache, fingerprint
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider
from fastapi.testclient import TestClient
from aether.verification import NliScores, PairVerifier, VerifierUnavailable
from aether.verification_model import OnnxNliPredictor


class _AlwaysEquivalent:
    model_revision = 'stub-nli-v1'

    def __init__(self, scores=None, error=None):
        self.scores = scores or NliScores(contradiction=0.01, entailment=0.97, neutral=0.02)
        self.error = error
        self.calls = []

    def predict(self, premise, hypothesis):
        self.calls.append((premise, hypothesis))
        if self.error is not None:
            raise self.error
        return self.scores


class PairVerifierTest(unittest.TestCase):
    def setUp(self):
        self.model = _AlwaysEquivalent()
        self.verifier = PairVerifier(
            self.model,
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )

    def test_protected_role_mismatch_refuses_even_with_inflated_similarity(self):
        decision = self.verifier.verify(
            "What is the GPU reservation for staff?",
            "What is the GPU reservation for students?",
            cosine_similarity=0.999,
        )
        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, 'protected_fact_mismatch')
        self.assertEqual(self.model.calls, [])

    def test_quantity_unit_date_currency_name_and_quote_mismatches_refuse(self):
        pairs = [
            ("What is the GPU reservation for students for 2 hours?", "What is the GPU reservation for students for 3 hours?"),
            ("What is the GPU reservation for students for 2 hours?", "What is the GPU reservation for students for 2 days?"),
            ("What is the GPU reservation for students on 2026-12-29?", "What is the GPU reservation for students on 2026-12-30?"),
            ("What is the GPU reservation for students at $5?", "What is the GPU reservation for students at $6?"),
            ("What is the GPU reservation for Alice?", "What is the GPU reservation for Bob?"),
            ('What is the GPU reservation for students under "GPU-A"?', 'What is the GPU reservation for students under "GPU-B"?'),
        ]
        for candidate, question in pairs:
            with self.subTest(candidate=candidate, question=question):
                decision = self.verifier.verify(candidate, question, cosine_similarity=0.999)
                self.assertFalse(decision.accepted)
                self.assertEqual(decision.reason, 'protected_fact_mismatch')
        self.assertEqual(self.model.calls, [])

    def test_negation_and_comparison_direction_mismatches_refuse(self):
        pairs = [
            ("Is the GPU reservation for students allowed?", "Is the GPU reservation for students not allowed?"),
            ("Is the GPU reservation for students at least 2 hours?", "Is the GPU reservation for students at most 2 hours?"),
        ]
        for candidate, question in pairs:
            with self.subTest(candidate=candidate, question=question):
                decision = self.verifier.verify(candidate, question, cosine_similarity=0.999)
                self.assertFalse(decision.accepted)
                self.assertEqual(decision.reason, 'protected_fact_mismatch')
        self.assertEqual(self.model.calls, [])

    def test_reviewed_paraphrase_requires_bidirectional_entailment(self):
        decision = self.verifier.verify(
            "What is the interactive login idle limit for users?",
            "For users, what limit applies to interactive login idle limit?",
            cosine_similarity=0.967,
        )
        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, 'verified_equivalent')
        self.assertEqual(len(self.model.calls), 2)

    def test_unmeasured_topic_is_disabled_even_with_confident_nli(self):
        decision = self.verifier.verify(
            'What is the GPU reservation for students?',
            'For students, what limit applies to GPU reservation?',
            cosine_similarity=0.99,
        )
        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, 'category_not_evaluated')
        self.assertEqual(self.model.calls, [])

    def test_low_similarity_and_ambiguous_or_contradictory_nli_abstain(self):
        low = self.verifier.verify(
            "What is the GPU reservation for students?",
            "What is the home storage quota for students?",
            cosine_similarity=0.84,
        )
        self.assertFalse(low.accepted)
        self.assertEqual(low.reason, 'similarity_below_threshold')

        self.model.scores = NliScores(contradiction=0.10, entailment=0.15, neutral=0.75)
        ambiguous = self.verifier.verify(
            "What is the interactive login idle limit for users?",
            "For users, what limit applies to interactive login idle limit?",
            cosine_similarity=0.967,
        )
        self.assertFalse(ambiguous.accepted)
        self.assertIn(ambiguous.reason, {'nli_ambiguous', 'nli_contradiction'})

    def test_verifier_outage_defaults_to_miss(self):
        unavailable = PairVerifier(
            _AlwaysEquivalent(error=VerifierUnavailable('offline')),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        decision = unavailable.verify(
            "What is the interactive login idle limit for users?",
            "For users, what limit applies to interactive login idle limit?",
            cosine_similarity=0.967,
        )
        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, 'verifier_unavailable')


class NliModelReadinessTest(unittest.TestCase):
    def test_missing_pinned_nli_model_reports_setup_error(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(VerifierUnavailable):
                OnnxNliPredictor(Path(directory) / 'missing-model')


class SemanticCandidateStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1000.0
        self.store = ExactCache(Path(self.tmp.name) / 'cache.sqlite', clock=lambda: self.now, ttl=10)

    def put(self, scope, key, *, partition='partition-a', revision='encoder-v1'):
        self.assertTrue(self.store.put_if_current(
            scope,
            key,
            0,
            {'text': 'original answer', 'finish_reason': 'stop', 'prompt_tokens': 5, 'completion_tokens': 2},
            metadata={
                'partition_fingerprint': partition,
                'question': 'What is the GPU reservation for students?',
                'corpus_digest': 'source-v1',
                'embedding_model_revision': revision,
                'embedding': [1.0, 0.0],
            },
        ))

    def test_candidates_require_current_scope_partition_encoder_and_expiry(self):
        self.put('scope-a', 'key-a')
        self.put('scope-a', 'key-b', partition='partition-b')
        self.put('scope-a', 'key-c', revision='encoder-v0')
        self.put('scope-b', 'key-d')

        candidates = self.store.semantic_candidates('scope-a', 0, 'partition-a', 'encoder-v1')
        self.assertEqual([item['key'] for item in candidates], ['key-a'])
        self.assertEqual(candidates[0]['result']['text'], 'original answer')

        self.store.clear('scope-a')
        self.assertEqual(self.store.semantic_candidates('scope-a', 1, 'partition-a', 'encoder-v1'), [])
        self.now += 10
        self.assertEqual(self.store.semantic_candidates('scope-b', 0, 'partition-a', 'encoder-v1'), [])

    def test_corrupt_candidate_is_removed_and_cannot_be_returned(self):
        self.put('scope-a', 'key-a')
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE entries SET result='broken' WHERE scope=? AND key=?", ('scope-a', 'key-a'))
            db.commit()
        self.assertEqual(self.store.semantic_candidates('scope-a', 0, 'partition-a', 'encoder-v1'), [])
        self.assertIsNone(self.store.get('scope-a', 'key-a'))


class _ConstantEncoder:
    dimension = 384

    def __init__(self, model_revision='stub-encoder-v1'):
        self.model_revision = model_revision

    def encode(self, texts):
        import numpy as np
        values = np.zeros((len(texts), self.dimension), dtype=np.float32)
        values[:, 0] = 1.0
        return values


class _CountingCache(ExactCache):
    def __init__(self, *args, **kwargs):
        self.put_calls = 0
        super().__init__(*args, **kwargs)

    def put_if_current(self, *args, **kwargs):
        self.put_calls += 1
        return super().put_if_current(*args, **kwargs)


class VerifiedGatewayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = [1000.0]
        self.store = _CountingCache(Path(self.tmp.name) / 'cache.sqlite', clock=lambda: self.now[0], ttl=10)
        self.provider = FixtureProvider()
        self.model = _AlwaysEquivalent()
        self.encoder = _ConstantEncoder()
        self.verifier = PairVerifier(
            self.model,
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        self.headers = {'Authorization': 'Bearer alice', 'X-Aether-Mode': 'verified'}
        self.client = self.make_client(self.encoder, self.verifier)

    def make_client(self, encoder, verifier):
        return TestClient(create_app(
            self.provider,
            credentials={'alice': ('tenant', 'alice', False), 'bob': ('tenant', 'bob', False)},
            cache=self.store,
            semantic_encoder=encoder,
            semantic_verifier=verifier,
        ))

    @staticmethod
    def body(question, system=None):
        messages = [] if system is None else [{'role': 'system', 'content': system}]
        messages.append({'role': 'user', 'content': question})
        return {'model': 'cedar-fixture', 'messages': messages}

    def post(self, question, *, headers=None, system=None):
        return self.client.post(
            '/v1/chat/completions',
            json=self.body(question, system),
            headers={**self.headers, **(headers or {})},
        )

    def test_reviewed_paraphrase_reuses_original_without_storing_replay_as_anchor(self):
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        first = self.post(direct)
        self.assertEqual(first.headers['x-aether-cache'], 'miss')
        self.assertEqual(first.json()['choices'][0]['message']['content'], '30 minutes')
        self.assertEqual(self.store.put_calls, 1)

        hit = self.post(paraphrase)
        repeated_hit = self.post(paraphrase)
        self.assertEqual(hit.headers['x-aether-cache'], 'verified')
        self.assertEqual(hit.headers['x-aether-reason'], 'verified_hit')
        self.assertEqual(repeated_hit.headers['x-aether-cache'], 'verified')
        self.assertEqual(self.provider.calls, 1)
        self.assertEqual(self.store.put_calls, 1)

    def test_protected_role_change_never_reuses_high_similarity_candidate(self):
        staff = self.post('What is the GPU reservation for staff?')
        student = self.post('What is the GPU reservation for students?')
        self.assertEqual(staff.json()['choices'][0]['message']['content'], '6 hours')
        self.assertEqual(student.json()['choices'][0]['message']['content'], '2 hours')
        self.assertNotEqual(student.headers['x-aether-cache'], 'verified')
        self.assertEqual(student.headers['x-aether-reason'], 'protected_fact_mismatch')
        self.assertEqual(self.provider.calls, 2)

    def test_user_version_instruction_and_encoder_revision_isolate_candidates(self):
        direct = 'What is the GPU reservation for students?'
        paraphrase = 'For students, what limit applies to GPU reservation?'
        self.post(direct)
        bob = self.post(paraphrase, headers={'Authorization': 'Bearer bob'})
        version = self.post(paraphrase, headers={'X-Aether-Corpus': 'v2'})
        instruction = self.post(paraphrase, system='Use the handbook carefully.')
        revised_encoder = self.make_client(_ConstantEncoder('stub-encoder-v2'), self.verifier)
        revised = revised_encoder.post(
            '/v1/chat/completions',
            json=self.body(paraphrase),
            headers=self.headers,
        )
        class RevisedNli(_AlwaysEquivalent):
            model_revision = 'stub-nli-v2'
        revised_verifier = PairVerifier(
            RevisedNli(),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        revised_nli = self.make_client(self.encoder, revised_verifier).post(
            '/v1/chat/completions',
            json=self.body(paraphrase),
            headers=self.headers,
        )
        self.assertNotEqual(bob.headers['x-aether-cache'], 'verified')
        self.assertNotEqual(version.headers['x-aether-cache'], 'verified')
        self.assertEqual(version.json()['choices'][0]['message']['content'], '3 hours')
        self.assertNotEqual(instruction.headers['x-aether-cache'], 'verified')
        self.assertNotEqual(revised.headers['x-aether-cache'], 'verified')
        self.assertNotEqual(revised_nli.headers['x-aether-cache'], 'verified')
        self.assertEqual(self.provider.calls, 6)

    def test_conflicting_accepted_candidates_fall_back_to_fresh_inference(self):
        from aether.cedar import RULES
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        self.post(direct)
        source_revision = fingerprint(RULES)
        vector = [1.0] + [0.0] * 383
        candidates = [
            {
                'key': 'candidate-a', 'generation': 0, 'expires': 1010.0,
                'question': direct, 'source_revision': source_revision,
                'embedding_model_revision': self.encoder.model_revision,
                'embedding': vector,
                'result': {'text': '30 minutes', 'finish_reason': 'stop', 'prompt_tokens': 12,
                           'completion_tokens': 2, 'evidence_ids': ['v1.login_idle']},
            },
            {
                'key': 'candidate-b', 'generation': 0, 'expires': 1010.0,
                'question': direct + ' ', 'source_revision': source_revision,
                'embedding_model_revision': self.encoder.model_revision,
                'embedding': vector,
                'result': {'text': '60 minutes', 'finish_reason': 'stop', 'prompt_tokens': 12,
                           'completion_tokens': 2, 'evidence_ids': ['v1.login_idle']},
            },
        ]
        with patch.object(self.store, 'semantic_candidates', return_value=candidates):
            response = self.post(paraphrase)
        self.assertEqual(response.headers['x-aether-reason'], 'conflicting_candidates')
        self.assertNotEqual(response.headers['x-aether-cache'], 'verified')
        self.assertEqual(response.json()['choices'][0]['message']['content'], '30 minutes')
        self.assertEqual(self.provider.calls, 2)

    def test_verifier_outage_and_cache_outage_fall_back_to_inference(self):
        import sqlite3
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        self.post(direct)
        with patch.object(self.store, 'semantic_candidates', side_effect=sqlite3.OperationalError('cache offline')):
            cache_outage = self.post(paraphrase)
        self.assertNotEqual(cache_outage.headers['x-aether-cache'], 'verified')
        self.assertEqual(cache_outage.headers['x-aether-reason'], 'cache_unavailable')

        queued_direct = 'What is the queued job limit for students?'
        queued_paraphrase = 'For students, what limit applies to queued job limit?'
        self.post(queued_direct)
        unavailable = PairVerifier(
            _AlwaysEquivalent(error=VerifierUnavailable('offline')),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        outage = self.make_client(self.encoder, unavailable).post(
            '/v1/chat/completions', json=self.body(queued_paraphrase), headers=self.headers,
        )
        self.assertNotEqual(outage.headers['x-aether-cache'], 'verified')
        self.assertEqual(outage.headers['x-aether-reason'], 'verifier_unavailable')
        self.assertEqual(self.provider.calls, 4)

    def test_expiry_during_slow_verification_prevents_replay(self):
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        self.post(direct)
        class ExpiringPredictor(_AlwaysEquivalent):
            def predict(inner_self, premise, hypothesis):
                result = super(ExpiringPredictor, inner_self).predict(premise, hypothesis)
                self.now[0] += 10
                return result
        expiring_verifier = PairVerifier(
            ExpiringPredictor(),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        client = self.make_client(self.encoder, expiring_verifier)
        response = client.post('/v1/chat/completions', json=self.body(paraphrase), headers=self.headers)
        self.assertNotEqual(response.headers['x-aether-cache'], 'verified')
        self.assertEqual(response.headers['x-aether-reason'], 'invalidated_or_expired')
        self.assertEqual(self.provider.calls, 2)

    def test_scope_clear_during_verification_prevents_replay_and_repopulation(self):
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        self.post(direct)
        scope = fingerprint(('tenant', 'alice'))
        store = self.store

        class ClearingPredictor(_AlwaysEquivalent):
            def predict(inner_self, premise, hypothesis):
                store.clear(scope)
                return super(ClearingPredictor, inner_self).predict(premise, hypothesis)

        clearing = PairVerifier(
            ClearingPredictor(),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        response = self.make_client(self.encoder, clearing).post(
            '/v1/chat/completions', json=self.body(paraphrase), headers=self.headers,
        )
        self.assertNotEqual(response.headers['x-aether-cache'], 'verified')
        self.assertEqual(response.headers['x-aether-reason'], 'invalidated_or_expired')
        self.assertEqual(self.provider.calls, 2)
        self.assertEqual(self.store.semantic_candidates(scope, 1, 'wrong-partition', 'stub-encoder-v1'), [])

    def test_source_change_during_verification_rejects_delivery(self):
        import aether.gateway as gateway
        from aether.cedar import RULES
        direct = 'What is the interactive login idle limit for users?'
        paraphrase = 'For users, what limit applies to interactive login idle limit?'
        self.post(direct)
        changed_rules = list(RULES)
        changed_rules[0] = {**changed_rules[0], 'topic': 'changed handbook topic'}

        class ChangingPredictor(_AlwaysEquivalent):
            def predict(inner_self, premise, hypothesis):
                gateway.RULES = tuple(changed_rules)
                return super(ChangingPredictor, inner_self).predict(premise, hypothesis)

        changing = PairVerifier(
            ChangingPredictor(),
            cosine_threshold=0.85,
            entailment_threshold=0.90,
            contradiction_ceiling=0.05,
        )
        original = gateway.RULES
        try:
            response = self.make_client(self.encoder, changing).post(
                '/v1/chat/completions', json=self.body(paraphrase), headers=self.headers,
            )
        finally:
            gateway.RULES = original
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['error']['category'], 'source_changed')
        self.assertEqual(self.provider.calls, 1)


if __name__ == '__main__':
    unittest.main()
