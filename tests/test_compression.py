import unittest

import numpy as np

from aether.compression import (
    ContextBudgetExceeded,
    Passage,
    compress_context,
    full_context,
    head_context,
    split_paragraphs,
)
from aether.providers import CompletionRequest


class _KeywordEncoder:
    dimension = 3
    model_revision = 'test-encoder-v1'

    def encode(self, texts):
        vectors = []
        for text in texts:
            lowered = text.casefold()
            if 'gpu' in lowered or 'reservation' in lowered:
                vectors.append([1.0, 0.0, 0.0])
            elif 'storage' in lowered or 'quota' in lowered:
                vectors.append([0.0, 1.0, 0.0])
            else:
                vectors.append([0.0, 0.0, 1.0])
        return np.asarray(vectors, dtype=np.float32)


class _TokenCounter:
    def count_prompt_tokens(self, request):
        # Includes fixed chat-template overhead in the test double.
        return 9 + len((request.system or '').split()) + len(request.question.split())


class PassageSplittingTest(unittest.TestCase):
    def test_paragraph_ids_and_headings_are_stable_and_explicit_links_are_kept(self):
        passages = split_paragraphs(
            'cedar.v1',
            '# GPU reservations\n\nFor students, reserve two hours.\n\nFor staff, reserve six hours.',
            passage_ids=('cedar.v1.students', 'cedar.v1.staff'),
            links={'cedar.v1.students': 'gpu-reservation', 'cedar.v1.staff': 'gpu-reservation'},
        )
        self.assertEqual([passage.passage_id for passage in passages], [
            'cedar.v1.students', 'cedar.v1.staff',
        ])
        self.assertIn('# GPU reservations', passages[0].text)
        self.assertEqual([passage.link_group for passage in passages], [
            'gpu-reservation', 'gpu-reservation',
        ])
        self.assertEqual([passage.order for passage in passages], [0, 1])

    def test_passage_ids_must_match_nonempty_paragraphs(self):
        with self.assertRaises(ValueError):
            split_paragraphs('cedar.v1', 'first\n\nsecond', passage_ids=('only-one',))


class CompressionSelectionTest(unittest.TestCase):
    def setUp(self):
        self.request = CompletionRequest(
            version='v1',
            system='Answer using only the supplied handbook evidence.',
            question='What is the GPU reservation for students?',
            temperature=0,
            max_tokens=40,
        )
        self.passages = (
            Passage('v1.storage-home', 'Students have a home storage quota of 20 GB.', 0),
            Passage('v1.storage-scratch', 'Scratch storage is retained for seven days.', 1),
            Passage(
                'v1.gpu-student', 'GPU students: 2 hours.', 2,
                link_group='gpu-rule',
            ),
            Passage(
                'v1.gpu-staff-exception', 'GPU staff: 6 hours.', 3,
                link_group='gpu-rule',
            ),
        )
        self.encoder = _KeywordEncoder()
        self.counter = _TokenCounter()
        self.budget = 42

    def test_compression_keeps_late_linked_exception_and_original_instructions_and_question(self):
        full = full_context(
            self.request, self.passages, token_counter=self.counter,
            context_limit_tokens=512,
        )
        compressed = compress_context(
            self.request,
            self.passages,
            encoder=self.encoder,
            token_counter=self.counter,
            prompt_budget_tokens=self.budget,
            context_limit_tokens=512,
        )
        self.assertGreater(full.prompt_tokens, compressed.prompt_tokens)
        self.assertEqual(compressed.request.question, self.request.question)
        self.assertTrue(compressed.request.system.startswith(self.request.system))
        self.assertEqual(compressed.passage_ids, ('v1.gpu-student', 'v1.gpu-staff-exception'))
        self.assertEqual(compressed.prompt_tokens, self.counter.count_prompt_tokens(compressed.request))
        self.assertLessEqual(compressed.prompt_tokens + self.request.max_tokens, 512)

    def test_head_baseline_is_a_prefix_and_can_omit_late_relevant_group(self):
        head = head_context(
            self.request,
            self.passages,
            token_counter=self.counter,
            prompt_budget_tokens=self.budget,
            context_limit_tokens=512,
        )
        self.assertEqual(head.passage_ids, ('v1.storage-home',))
        self.assertNotIn('v1.gpu-staff-exception', head.passage_ids)

    def test_full_baseline_reports_when_it_exceeds_target_prompt_budget(self):
        full = full_context(
            self.request, self.passages, token_counter=self.counter,
            prompt_budget_tokens=self.budget, context_limit_tokens=512,
        )
        self.assertFalse(full.meets_prompt_budget)
        self.assertTrue(full.fits_context)
        self.assertEqual(full.request.question, self.request.question)
        self.assertTrue(full.request.system.startswith(self.request.system))

    def test_compressor_falls_back_to_full_evidence_when_no_group_fits_target(self):
        budget = 30
        full = full_context(
            self.request, self.passages, token_counter=self.counter,
            prompt_budget_tokens=budget, context_limit_tokens=512,
        )
        compressed = compress_context(
            self.request, self.passages, encoder=self.encoder,
            token_counter=self.counter, prompt_budget_tokens=budget,
            context_limit_tokens=512,
        )
        self.assertEqual(compressed.strategy, 'full_fallback')
        self.assertFalse(compressed.meets_prompt_budget)
        self.assertTrue(compressed.fits_context)
        self.assertEqual(compressed.passage_ids, full.passage_ids)

    def test_impossible_budget_fails_instead_of_dropping_evidence_or_truncating(self):
        with self.assertRaises(ContextBudgetExceeded):
            compress_context(
                self.request,
                self.passages,
                encoder=self.encoder,
                token_counter=self.counter,
                prompt_budget_tokens=8,
                context_limit_tokens=64,
            )

    def test_linked_passages_are_returned_in_source_order(self):
        passages = (
            Passage('late-exception', 'For staff, the same GPU is 6 hours.', 9, 'gpu'),
            Passage('early-rule', 'For students, GPU reservation is 2 hours.', 2, 'gpu'),
        )
        result = compress_context(
            self.request, passages, encoder=self.encoder, token_counter=self.counter,
            prompt_budget_tokens=64, context_limit_tokens=512,
        )
        self.assertEqual(result.passage_ids, ('early-rule', 'late-exception'))


if __name__ == '__main__':
    unittest.main()
