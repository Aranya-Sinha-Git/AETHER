"""Fast integrity and scoring checks for the frozen T15 evaluation runner."""

from __future__ import annotations

import copy
import os
from pathlib import Path
import tempfile
import unittest

from scripts.evaluate_t15 import (
    _event,
    build_workloads,
    fact_correct,
    load_locked_inputs,
    normalize_answer,
    token_f1,
    validate_dataset,
    wilson_interval,
    _worst_failures_by_question,
    _independent_family_quality,
    _memory_snapshot,
)


ROOT = Path(__file__).resolve().parents[1]


class T15EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.lock, cls.dataset = load_locked_inputs(ROOT / 'project')

    def test_hash_locked_dataset_passes_full_schema_validation(self):
        result = validate_dataset(self.dataset, self.manifest)
        self.assertEqual(result, {
            'rule_families': 20,
            'question_rows': 160,
            'passages': 80,
            'unique_fact_values': 80,
            'value_overlap_with_excluded_cedar': 0,
            'old_values_in_dataset_text': 0,
        })

    def test_changed_dataset_is_rejected_before_json_parsing(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            for name in ('t15-data-lock.json', 't15-run-manifest.json', 't15-blind-dataset.json'):
                (project / name).write_bytes((ROOT / 'project' / name).read_bytes())
            dataset_path = project / 't15-blind-dataset.json'
            dataset_path.write_bytes(b'{not-json')
            with self.assertRaisesRegex(RuntimeError, 'T15 blind dataset does not match'):
                load_locked_inputs(project)

    def test_locked_json_hashes_accept_crlf_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            for name in ('t15-data-lock.json', 't15-run-manifest.json', 't15-blind-dataset.json'):
                content = (ROOT / 'project' / name).read_bytes()
                (project / name).write_bytes(content.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
            manifest, lock, dataset = load_locked_inputs(project)
            result = validate_dataset(dataset, manifest)
            self.assertEqual(lock['status'], 'locked')
            self.assertEqual(result['rule_families'], 20)

    def test_missing_evidence_id_is_rejected(self):
        dataset = copy.deepcopy(self.dataset)
        dataset['families'][0]['questions']['v1']['direct']['evidence_ids'] = ['missing']
        with self.assertRaisesRegex(ValueError, 'evidence IDs do not resolve'):
            validate_dataset(dataset, self.manifest)

    def test_version_first_question_layout_builds_all_frozen_traces(self):
        event = _event(self.dataset['families'][0], 'direct', 'v1', 4)
        self.assertEqual(event['version'], 'v1')
        self.assertEqual(event['question_type'], 'direct')
        self.assertEqual(event['gold_answer'], self.dataset['families'][0]['questions']['v1']['direct']['gold_answer'])
        workloads = build_workloads(self.dataset, self.manifest)
        self.assertEqual(
            {name: len(events) for name, events in workloads.items()},
            {'mostly_unique': 20, 'repeated_exact': 10, 'paraphrase_heavy': 10,
             'skewed_popularity': 10, 'changing_version': 10},
        )
        self.assertEqual(workloads, build_workloads(self.dataset, self.manifest))

    def test_frozen_answer_scoring_distinguishes_near_miss(self):
        event = _event(self.dataset['families'][0], 'near_miss', 'v1', 0)
        expected = f"No. The {event['topic']} for {event['subject']} is {event['main_value']}."
        self.assertTrue(fact_correct(expected, event))
        self.assertFalse(fact_correct(expected.replace('No.', 'Yes.'), event))
        two_hour_event = {
            'question_type': 'direct', 'topic': 'queued job limit', 'subject': 'students',
            'main_value': '2 hours', 'exception_subject': 'staff', 'exception_value': '4 hours',
        }
        self.assertFalse(fact_correct('The queued job limit for students is 12 hours.', two_hour_event))
        self.assertEqual(normalize_answer('The 9 hours!'), '9 hours')
        self.assertEqual(token_f1('No, limit is 9 hours.', 'No. Limit is 9 hours.'), 1.0)

    def test_zero_denominators_are_undefined(self):
        self.assertIsNone(wilson_interval(0, 0))
        self.assertGreater(wilson_interval(3, 5)['low'], 0)
        self.assertLess(wilson_interval(3, 5)['high'], 1)

    def test_worst_failures_deduplicate_configurations_and_repeats(self):
        def failure(family, config, f1):
            return {
                'family_id': family, 'version': 'v2', 'question_type': 'exception',
                'configuration': config, 'workload': 'mostly_unique', 'event_id': family,
                'fact_correct': False, 'http_status': 200, 'token_f1': f1,
                'answer': f'answer {f1}', 'question': 'question', 'gold_answer': 'gold',
            }

        rows = [failure('rule-a', 'baseline', .5), failure('rule-a', 'baseline', .5),
                failure('rule-a', 'compression', .5), failure('rule-b', 'baseline', .7),
                failure('rule-c', 'baseline', .8), failure('rule-d', 'baseline', .9)]
        worst = _worst_failures_by_question(rows)
        self.assertEqual([row['family_id'] for row in worst], ['rule-a', 'rule-b', 'rule-c'])
        self.assertEqual(worst[0]['failed_observations'], 3)
        self.assertEqual(worst[0]['failing_configurations'], ['baseline', 'compression'])

    def test_family_quality_collapses_repeated_measurements(self):
        row = {
            'configuration': 'baseline', 'workload': 'mostly_unique',
            'cache_state': 'not_applicable', 'family_id': 'rule-a', 'version': 'v2',
            'question_type': 'direct', 'question': 'q1', 'answer': 'a1',
            'normalized_exact_match': True, 'fact_correct': True,
        }
        rows = [dict(row), dict(row), dict(row)]
        rows[1]['event_id'] = 'repeat-1'
        rows[2]['event_id'] = 'repeat-2'
        summary = _independent_family_quality(rows)[0]
        self.assertEqual(summary['independent_families'], 1)
        self.assertEqual(summary['unique_question_variants'], 1)
        self.assertEqual(summary['all_questions_exact_match_families']['successes'], 1)

    @unittest.skipUnless(os.name == 'nt', 'Windows process counters are specific to the frozen T15 host.')
    def test_windows_process_peak_working_set_is_available(self):
        snapshot = _memory_snapshot()
        self.assertIsNotNone(snapshot)
        self.assertGreater(snapshot['current_working_set_mib'], 0)
        self.assertGreaterEqual(snapshot['peak_working_set_mib'], snapshot['current_working_set_mib'])


if __name__ == '__main__':
    unittest.main()
