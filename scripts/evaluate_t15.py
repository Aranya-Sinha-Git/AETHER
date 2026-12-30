"""Run the frozen six-configuration T15 evaluation on a hash-locked blind set."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from importlib.metadata import PackageNotFoundError, version as package_version

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx

from aether.cache import ExactCache, fingerprint
from aether.cedar import RULES as CEDAR_RULES, answers as cedar_answers
from aether.compression import Passage, full_context
from aether.gateway import create_app
from aether.providers import CompletionRequest
from aether.providers.fixture import FixtureProvider
from aether.providers.local import LocalLlamaProvider, MODEL_ID
from aether.retrieval import EmbeddingRecord, cosine_top_k
from aether.retrieval.encoder import FastEmbedSentenceEncoder
from aether.verification import PairVerifier
from aether.verification_model import OnnxNliPredictor


FORBIDDEN_OLD_VALUES = {
    '0 hours', '1 working day', '2 hours', '2 GB', '3 hours',
    '3 working days', '4 jobs', '4 hours', '5 GB', '6 hours', '7 days',
    '8 hours', '8 jobs', '10 GB', '10 jobs', '10 people', '12 hours',
    '14 days', '20 GB', '20 jobs', '30 days', '30 minutes', '30 people',
    '48 hours', '50 GB', '60 days', '60 minutes', '90 days', '180 days',
}
QUESTION_TYPES = ('direct', 'paraphrase', 'near_miss', 'exception')
REUSABLE_RELATIONS = {'equivalent'}
NON_REUSABLE_RELATIONS = {'not_equivalent'}


class NoReuseCache:
    """Evaluation adapter: keep gateway compression enabled while refusing reuse."""

    ttl = 900

    def generation(self, scope, *, expires=None):
        return 0

    def get(self, scope, key, *, expires=None):
        return None

    def put_if_current(self, scope, key, generation, value, *, expires=None,
                       metadata=None, deadline=None):
        return False

    def purge_expired(self):
        return 0

    def clear(self, scope=None, *, deadline=None):
        return 0


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _locked_json_hashes(value: bytes) -> set[str]:
    """Accept the same JSON bytes under LF or CRLF Git checkout conversion."""
    normalized = value.replace(b'\r\n', b'\n')
    crlf = normalized.replace(b'\n', b'\r\n')
    return {_sha256_bytes(candidate) for candidate in (value, normalized, crlf)}


def _contains_phrase(text: str, phrase: str) -> bool:
    normalized_text = normalize_answer(text)
    normalized_phrase = normalize_answer(phrase)
    return bool(normalized_phrase) and f' {normalized_phrase} ' in f' {normalized_text} '


def load_locked_inputs(project_dir: Path) -> tuple[dict, dict, dict]:
    """Check the committed lock before reading or parsing the blind dataset."""
    lock_path = project_dir / 't15-data-lock.json'
    lock = json.loads(lock_path.read_text(encoding='utf-8'))
    if lock.get('status') != 'locked':
        raise RuntimeError('T15 data lock is not active; refusing to open the dataset.')
    manifest_path = project_dir / 't15-run-manifest.json'
    manifest_bytes = manifest_path.read_bytes()
    if lock.get('manifest_sha256') not in _locked_json_hashes(manifest_bytes):
        raise RuntimeError('T15 run manifest does not match the committed data lock.')
    dataset_path = project_dir / 't15-blind-dataset.json'
    dataset_bytes = dataset_path.read_bytes()
    if lock.get('dataset_sha256') not in _locked_json_hashes(dataset_bytes):
        raise RuntimeError('T15 blind dataset does not match the committed data lock.')
    manifest = json.loads(manifest_bytes.decode('utf-8'))
    dataset = json.loads(dataset_bytes.decode('utf-8'))
    return manifest, lock, dataset


def validate_dataset(dataset: dict, manifest: dict) -> dict:
    """Validate split size, identities, labels, passages and frozen vocabulary."""
    if dataset.get('synthetic') is not True or dataset.get('human_reviewed') is not False:
        raise ValueError('T15 dataset must be labelled synthetic and not human-reviewed.')
    families = dataset.get('families')
    expected = manifest['evaluation_data']
    if not isinstance(families, list) or len(families) != expected['rule_families']:
        raise ValueError('T15 dataset has the wrong family count.')
    topic_set = set(expected['topic_vocabulary'])
    role_set = set(expected['protected_role_vocabulary'])
    seen_ids: set[str] = set()
    seen_passage_ids: set[str] = set()
    seen_families: set[str] = set()
    seen_topic_subject: set[tuple[str, str]] = set()
    observed_values: set[str] = set()
    total_questions = 0
    total_passages = 0

    for family in families:
        family_id = family.get('id')
        family_name = family.get('family')
        topic = family.get('topic')
        subject = family.get('subject')
        exception_subject = family.get('exception_subject')
        if not all(isinstance(value, str) and value.strip()
                   for value in (family_id, family_name, topic, subject, exception_subject)):
            raise ValueError('T15 family identity and protected facts must be nonempty strings.')
        if family_id in seen_ids or family_name in seen_families:
            raise ValueError('T15 rule families must have unique IDs and family names.')
        if topic not in topic_set or subject not in role_set or exception_subject not in role_set:
            raise ValueError('T15 family uses vocabulary outside the frozen verifier policy.')
        pair = (topic, subject)
        if pair in seen_topic_subject:
            raise ValueError('T15 topic/subject pairs must be unique to avoid ambiguous anchors.')
        seen_ids.add(family_id)
        seen_families.add(family_name)
        seen_topic_subject.add(pair)

        versions = family.get('versions')
        if not isinstance(versions, dict) or set(versions) != {'v1', 'v2'}:
            raise ValueError('Each T15 family must have v1 and v2.')
        passage_ids_by_version: dict[str, set[str]] = {}
        passage_text_by_version: dict[str, dict[str, str]] = {}
        for version in ('v1', 'v2'):
            record = versions[version]
            main_value = record.get('main_value')
            exception_value = record.get('exception_value')
            if not all(isinstance(value, str) and value.strip()
                       for value in (main_value, exception_value)):
                raise ValueError('T15 main and exception values must be nonempty strings.')
            if main_value == exception_value:
                raise ValueError('T15 main and exception values must differ within a version.')
            observed_values.update((main_value.casefold(), exception_value.casefold()))
            passages = record.get('passages')
            if not isinstance(passages, list) or len(passages) != 2:
                raise ValueError('Each T15 family/version needs a main and exception passage.')
            passage_ids: set[str] = set()
            passage_texts: dict[str, str] = {}
            orders: set[int] = set()
            for passage in passages:
                passage_id = passage.get('passage_id')
                text = passage.get('text')
                order = passage.get('order')
                if (not isinstance(passage_id, str) or not passage_id.strip()
                        or not isinstance(text, str) or not text.strip()
                        or isinstance(order, bool) or not isinstance(order, int)):
                    raise ValueError('T15 passage records have invalid IDs, text or order.')
                expected_link_group = f'{family_id}-{version}'
                if (passage_id in passage_ids or passage_id in seen_passage_ids
                        or passage.get('link_group') != expected_link_group):
                    raise ValueError('T15 passage IDs must be unique and linked to their family.')
                passage_ids.add(passage_id)
                seen_passage_ids.add(passage_id)
                passage_texts[passage_id] = text
                orders.add(order)
            if len(orders) != 2:
                raise ValueError('T15 passage order values must be distinct within a family/version.')
            passage_ids_by_version[version] = passage_ids
            passage_text_by_version[version] = passage_texts
            total_passages += len(passages)

        if versions['v1']['main_value'] == versions['v2']['main_value']:
            raise ValueError('T15 main value must change between versions.')
        if versions['v1']['exception_value'] == versions['v2']['exception_value']:
            raise ValueError('T15 exception value must change between versions.')

        questions = family.get('questions')
        if not isinstance(questions, dict) or set(questions) != {'v1', 'v2'}:
            raise ValueError('T15 family must include v1 and v2 question sets.')
        for version in ('v1', 'v2'):
            record = versions[version]
            by_type = questions[version]
            if not isinstance(by_type, dict) or set(by_type) != set(QUESTION_TYPES):
                raise ValueError('Each T15 version must include all four question types.')
            for question_type in QUESTION_TYPES:
                row = by_type[question_type]
                expected_relation = (
                    'equivalent' if question_type in ('direct', 'paraphrase') else 'not_equivalent'
                )
                if (not isinstance(row.get('text'), str) or not row['text'].strip()
                        or not isinstance(row.get('gold_answer'), str) or not row['gold_answer'].strip()
                        or row.get('relation_to_direct') != expected_relation):
                    raise ValueError('T15 question text, gold answer or frozen relation label is invalid.')
                evidence_ids = row.get('evidence_ids')
                if (not isinstance(evidence_ids, list) or not evidence_ids
                        or not set(evidence_ids).issubset(passage_ids_by_version[version])):
                    raise ValueError('T15 question evidence IDs do not resolve in this version.')
                is_exception = question_type == 'exception'
                expected_value = record['exception_value'] if is_exception else record['main_value']
                expected_subject = exception_subject if is_exception else subject
                evidence_text = ' '.join(passage_text_by_version[version][item] for item in evidence_ids)
                if (not _contains_phrase(evidence_text, topic)
                        or not _contains_phrase(evidence_text, expected_subject)
                        or not _contains_phrase(evidence_text, expected_value)):
                    raise ValueError(
                        f'T15 evidence misses labelled fact for {family_id}/{version}/{question_type}.'
                    )
                event = {
                    'topic': topic,
                    'subject': subject,
                    'exception_subject': exception_subject,
                    'main_value': record['main_value'],
                    'exception_value': record['exception_value'],
                    'question_type': question_type,
                }
                if not fact_correct(row['gold_answer'], event):
                    raise ValueError('T15 gold answer does not satisfy the frozen fact rubric.')
                total_questions += 1

    old_values = {value.casefold() for value in FORBIDDEN_OLD_VALUES}
    for rule in CEDAR_RULES:
        old_values.update(value.casefold() for value in rule['values'].values())
        old_values.add(rule['exception_value'].casefold())
        for version in ('v1', 'v2'):
            old_values.add(cedar_answers(version, rule['id'], 'exception').casefold())
    dataset_text = json.dumps(dataset, ensure_ascii=False).casefold()
    text_overlaps = {
        value for value in old_values
        if re.search(r'(?<![a-z0-9])' + re.escape(value) + r'(?![a-z0-9])', dataset_text)
    }
    overlap = old_values & observed_values
    if overlap or text_overlaps:
        raise ValueError('T15 dataset contains a value from the excluded Cedar set.')
    if len(observed_values) != expected['rule_families'] * 2 * 2:
        raise ValueError('T15 main/exception values must be unique across the locked dataset.')
    if total_questions != expected['expected_labelled_question_rows']:
        raise ValueError('T15 dataset has the wrong labelled question count.')
    if total_passages != expected['rule_families'] * 2 * 2:
        raise ValueError('T15 dataset has the wrong passage count.')
    return {
        'rule_families': len(families),
        'question_rows': total_questions,
        'passages': total_passages,
        'unique_fact_values': len(observed_values),
        'value_overlap_with_excluded_cedar': 0,
        'old_values_in_dataset_text': 0,
    }


def validate_runtime_identity(provider, encoder, predictor, manifest: dict) -> dict:
    """Refuse a run unless all loaded model and runtime identities are frozen."""
    model = manifest['model']
    identity = provider.cache_identity
    expected_identity = {
        'provider': model['provider'],
        'model_id': model['model_id'],
        'model_revision': model['model_revision'],
        'model_sha256': model['model_sha256'],
        'runtime_version': model['runtime_version'],
        'context_size': model['n_ctx'],
        'threads': model['n_threads'],
        'gpu_layers': model['n_gpu_layers'],
        'generation_defaults': model['generation_defaults'],
    }
    if not isinstance(identity, dict) or any(identity.get(key) != value for key, value in expected_identity.items()):
        raise RuntimeError('Loaded local provider identity differs from the frozen manifest.')
    policy = manifest['retrieval_and_verification']
    if (encoder.model_revision != policy['embedding_revision']
            or predictor.model_revision != policy['verifier_revision']
            or predictor.onnx_revision != policy['onnx_revision']):
        raise RuntimeError('Loaded retrieval or verifier revision differs from the frozen manifest.')
    for distribution, expected in (
        ('llama-cpp-python', model['runtime_version']),
        ('fastembed', policy['embedding_runtime'].split('==', 1)[1]),
        ('onnxruntime', policy['onnx_runtime'].split('==', 1)[1]),
    ):
        try:
            actual = package_version(distribution)
        except PackageNotFoundError as exc:
            raise RuntimeError(f'Required frozen runtime {distribution} is unavailable.') from exc
        if actual != expected:
            raise RuntimeError(f'{distribution} version {actual} differs from frozen {expected}.')
    return {
        'provider': identity,
        'embedding_revision': encoder.model_revision,
        'verifier_revision': predictor.model_revision,
        'onnx_revision': predictor.onnx_revision,
        'runtime_versions': {
            distribution: package_version(distribution)
            for distribution in ('llama-cpp-python', 'fastembed', 'onnxruntime')
        },
    }


def build_documents(dataset: dict) -> dict[str, tuple[Passage, ...]]:
    documents = {}
    for version in ('v1', 'v2'):
        passages = []
        for family in dataset['families']:
            for record in family['versions'][version]['passages']:
                passages.append(Passage(
                    passage_id=record['passage_id'],
                    text=record['text'],
                    order=record['order'],
                    link_group=record['link_group'],
                ))
        documents[version] = tuple(sorted(passages, key=lambda passage: passage.order))
    return documents


def _event(family: dict, question_type: str, version: str, occurrence: int) -> dict:
    question = family['questions'][version][question_type]
    version_data = family['versions'][version]
    return {
        'event_id': f'{family["id"]}:{question_type}:{version}:{occurrence}',
        'family_id': family['id'],
        'topic': family['topic'],
        'subject': family['subject'],
        'exception_subject': family['exception_subject'],
        'question_type': question_type,
        'version': version,
        'question': question['text'],
        'gold_answer': question['gold_answer'],
        'evidence_ids': question['evidence_ids'],
        'relation_to_direct': question['relation_to_direct'],
        'main_value': version_data['main_value'],
        'exception_value': version_data['exception_value'],
    }


def build_workloads(dataset: dict, manifest: dict) -> dict[str, list[dict]]:
    families = dataset['families']
    if len(families) != 20:
        raise ValueError('Frozen T15 traces require exactly 20 ordered families.')
    workloads = {}
    unique_types = ('direct', 'paraphrase', 'near_miss', 'exception')
    workloads['mostly_unique'] = [
        _event(family, unique_types[index % len(unique_types)], 'v2', index)
        for index, family in enumerate(families)
    ]

    anchors = [_event(families[index], 'direct', 'v2', index) for index in range(5)]
    workloads['repeated_exact'] = anchors + [
        _event(families[index], 'direct', 'v2', index + 100) for index in range(5)
    ]

    para_anchors = [_event(families[index + 5], 'direct', 'v2', index) for index in range(5)]
    para_queries = [_event(families[index + 5], 'paraphrase', 'v2', index + 100) for index in range(5)]
    workloads['paraphrase_heavy'] = para_anchors + para_queries

    skew_families = (families[10], families[11])
    skew_anchors = [_event(family, 'direct', 'v2', index) for index, family in enumerate(skew_families)]
    seed = manifest['workloads'][3]['construction']
    if 'seed 20261230' not in seed:
        raise ValueError('T15 popularity seed differs from the frozen manifest.')
    chooser = random.Random(20261230)
    weights = (0.8, 0.2)
    selected = chooser.choices((0, 1), weights=weights, k=8)
    skew_repeats = [
        _event(skew_families[index], 'direct', 'v2', 100 + repeat)
        for repeat, index in enumerate(selected)
    ]
    workloads['skewed_popularity'] = skew_anchors + skew_repeats

    changing_families = families[15:20]
    version_one = [_event(family, 'direct', 'v1', index) for index, family in enumerate(changing_families)]
    version_two = [_event(family, 'direct', 'v2', index + 100) for index, family in enumerate(changing_families)]
    workloads['changing_version'] = version_one + version_two

    for spec in manifest['workloads']:
        if len(workloads[spec['id']]) != spec['events']:
            raise ValueError(f'Generated T15 trace length disagrees for {spec["id"]}.')
    return workloads


def normalize_answer(text: str) -> str:
    value = re.sub(r'[^a-z0-9]+', ' ', text.casefold())
    tokens = [token for token in value.split() if token not in {'a', 'an', 'the'}]
    return ' '.join(tokens)


def token_f1(prediction: str, gold: str) -> float:
    predicted = normalize_answer(prediction).split()
    expected = normalize_answer(gold).split()
    if not predicted and not expected:
        return 1.0
    if not predicted or not expected:
        return 0.0
    overlap = Counter(predicted) & Counter(expected)
    common = sum(overlap.values())
    if common == 0:
        return 0.0
    precision = common / len(predicted)
    recall = common / len(expected)
    return 2 * precision * recall / (precision + recall)


def fact_correct(answer: str | None, event: dict) -> bool:
    if not isinstance(answer, str) or not answer.strip():
        return False
    normalized = normalize_answer(answer)
    topic = normalize_answer(event['topic'])
    if event['question_type'] == 'exception':
        value = normalize_answer(event['exception_value'])
        subject = normalize_answer(event['exception_subject'])
        identifies_rule = _contains_phrase(normalized, subject) or _contains_phrase(normalized, topic)
        return _contains_phrase(normalized, value) and identifies_rule
    value = normalize_answer(event['main_value'])
    subject = normalize_answer(event['subject'])
    identifies_rule = _contains_phrase(normalized, subject) or _contains_phrase(normalized, topic)
    if event['question_type'] == 'near_miss':
        negation = bool(re.search(r'\b(no|not|never|false)\b', normalized))
        return _contains_phrase(normalized, value) and identifies_rule and negation
    return _contains_phrase(normalized, value) and identifies_rule


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> dict | None:
    if total == 0:
        return None
    proportion = successes / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    margin = z * math.sqrt((proportion * (1 - proportion) + z * z / (4 * total)) / total) / denominator
    return {'low': max(0.0, center - margin), 'high': min(1.0, center + margin)}


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(percentile * len(ordered)) - 1)
    return ordered[min(index, len(ordered) - 1)]


def _memory_snapshot() -> dict | None:
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes

    class ProcessMemoryCountersEx(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD),
            ('PageFaultCount', wintypes.DWORD),
            ('PeakWorkingSetSize', ctypes.c_size_t),
            ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t),
            ('PeakPagefileUsage', ctypes.c_size_t),
            ('PrivateUsage', ctypes.c_size_t),
        ]

    counters = ProcessMemoryCountersEx()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    get_current_process = kernel32.GetCurrentProcess
    get_current_process.argtypes = []
    get_current_process.restype = wintypes.HANDLE
    get_process_memory_info = psapi.GetProcessMemoryInfo
    get_process_memory_info.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(ProcessMemoryCountersEx),
        wintypes.DWORD,
    ]
    get_process_memory_info.restype = wintypes.BOOL
    process = get_current_process()
    ok = get_process_memory_info(process, ctypes.byref(counters), counters.cb)
    if not ok:
        raise OSError(ctypes.get_last_error(), 'GetProcessMemoryInfo failed')
    mib = 1024 * 1024
    return {
        'current_working_set_mib': counters.WorkingSetSize / mib,
        'peak_working_set_mib': counters.PeakWorkingSetSize / mib,
        'peak_pagefile_mib': counters.PeakPagefileUsage / mib,
        'measurement': 'Windows GetProcessMemoryInfo for the evaluator process',
    }


def _nvidia_memory_used_mib() -> int | None:
    try:
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
            capture_output=True, text=True, timeout=5, check=True,
        )
        value = result.stdout.strip().splitlines()[0].strip()
        return int(value)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def _full_prompt_token_counts(
    provider: LocalLlamaProvider, documents: dict, manifest: dict, dataset: dict,
) -> dict:
    system = manifest['gateway']['system_instruction']
    counts = {}
    for version, passages in documents.items():
        version_counts = []
        for family in dataset['families']:
            for question_type in QUESTION_TYPES:
                request = CompletionRequest(
                    version,
                    system,
                    family['questions'][version][question_type]['text'],
                    manifest['model']['temperature'],
                    manifest['model']['max_tokens'],
                )
                variant = full_context(
                    request,
                    passages,
                    token_counter=provider,
                    context_limit_tokens=provider.context_size,
                )
                version_counts.append(variant.prompt_tokens)
        count = max(version_counts)
        if count > manifest['evaluation_data']['source_token_cap_per_version']:
            raise ValueError(f'{version} source exceeds the frozen 1,200-token cap ({count}).')
        counts[version] = count
    return counts


def _config_response_settings(configuration: dict) -> tuple[str, str, object | None]:
    mode = configuration['gateway_mode']
    compression = configuration['compression']
    if configuration['cache_adapter'] == 'ExactCache':
        return mode, compression, 'exact'
    if configuration['cache_adapter'].startswith('evaluation-only no-reuse'):
        return mode, compression, 'no_reuse'
    return mode, compression, None


async def _post_event(
    client: httpx.AsyncClient,
    provider: LocalLlamaProvider,
    event: dict,
    configuration: dict,
    manifest: dict,
    *,
    encoder: FastEmbedSentenceEncoder | None = None,
    cosine_rows: list[EmbeddingRecord] | None = None,
    cosine_metadata: dict[str, dict] | None = None,
    source_revisions: dict[str, str] | None = None,
) -> dict:
    started = time.perf_counter()
    candidate = None
    if configuration['offline_cosine_candidates']:
        if encoder is None or cosine_rows is None or cosine_metadata is None or source_revisions is None:
            raise RuntimeError('Cosine-only configuration requires its offline retrieval state.')
        vector = encoder.encode([event['question']], batch_size=1)[0]
        if cosine_rows:
            hits = cosine_top_k(
                vector,
                cosine_rows,
                partition=event['version'],
                current_source_revisions=source_revisions,
                model_revision=encoder.model_revision,
                k=1,
            )
            if hits:
                hit = hits[0]
                candidate = {'stable_id': hit.stable_id, 'cosine': hit.score,
                             **cosine_metadata[hit.stable_id]}
        query_vector = vector
    else:
        query_vector = None

    body = {
        'model': MODEL_ID,
        'messages': [
            {'role': 'system', 'content': manifest['gateway']['system_instruction']},
            {'role': 'user', 'content': event['question']},
        ],
        'temperature': manifest['model']['temperature'],
        'max_tokens': manifest['model']['max_tokens'],
    }
    headers = {
        'Authorization': 'Bearer t15-eval',
        'X-Aether-Corpus': event['version'],
        'X-Aether-Mode': configuration['gateway_mode'],
        'X-Aether-Compression': configuration['compression'],
    }
    calls_before = provider.calls
    response = await client.post('/v1/chat/completions', json=body, headers=headers)
    elapsed_ms = (time.perf_counter() - started) * 1000
    calls_after = provider.calls
    payload = response.json()
    answer = payload.get('choices', [{}])[0].get('message', {}).get('content')
    context = payload.get('aether', {}).get('context')
    if not isinstance(context, dict):
        context = None
    normalized_answer = normalize_answer(answer or '')
    row = {
        'event_id': event['event_id'],
        'family_id': event['family_id'],
        'version': event['version'],
        'question_type': event['question_type'],
        'relation_to_direct': event['relation_to_direct'],
        'question': event['question'],
        'gold_answer': event['gold_answer'],
        'evidence_ids': event['evidence_ids'],
        'answer': answer,
        'http_status': response.status_code,
        'error': payload.get('error'),
        'cache': response.headers.get('x-aether-cache'),
        'reason': response.headers.get('x-aether-reason'),
        'provider_calls': calls_after - calls_before,
        'client_wall_ms': elapsed_ms,
        'prompt_tokens': (context or {}).get('prompt_tokens', payload.get('usage', {}).get('prompt_tokens')),
        'completion_tokens': payload.get('usage', {}).get('completion_tokens'),
        'context': context,
        'fact_correct': fact_correct(answer, event),
        'normalized_exact_match': normalized_answer == normalize_answer(event['gold_answer']),
        'token_f1': token_f1(answer or '', event['gold_answer']),
        'offline_cosine_candidate': candidate,
    }
    if query_vector is not None and cosine_rows is not None and cosine_metadata is not None and source_revisions is not None:
        stable_id = f'{event["event_id"]}:{len(cosine_rows)}'
        source_revision = source_revisions.get(stable_id)
        if source_revision is None:
            source_revision = _document_revision_for_event(event, client)
            source_revisions[stable_id] = source_revision
        cosine_rows.append(EmbeddingRecord(
            stable_id=stable_id,
            partition=event['version'],
            source_revision=source_revision,
            model_revision=encoder.model_revision,
            vector=query_vector,
        ))
        cosine_metadata[stable_id] = {
            'family_id': event['family_id'],
            'question_type': event['question_type'],
            'fact_correct': row['fact_correct'],
            'token_f1': row['token_f1'],
        }
    return row


def _document_revision_for_event(event: dict, client: httpx.AsyncClient) -> str:
    # The caller fills the canonical per-version digest in client state before a trace.
    revisions = getattr(client, '_aether_t15_document_revisions', None)
    if not isinstance(revisions, dict) or event['version'] not in revisions:
        raise RuntimeError('T15 offline cosine document revision was not initialized.')
    return revisions[event['version']]


async def _run_trace(
    client: httpx.AsyncClient,
    provider: LocalLlamaProvider,
    events: list[dict],
    configuration: dict,
    manifest: dict,
    *,
    encoder: FastEmbedSentenceEncoder,
    documents: dict[str, tuple[Passage, ...]],
    warm_families: set[tuple[str, str]] | None = None,
) -> list[dict]:
    rows = []
    seen_reusable: set[tuple[str, str]] = set()
    if warm_families:
        seen_reusable.update(warm_families)
    cosine_rows: list[EmbeddingRecord] = []
    cosine_metadata: dict[str, dict] = {}
    source_revisions = {
        version: fingerprint([asdict(passage) for passage in passages])
        for version, passages in documents.items()
    }
    client._aether_t15_document_revisions = source_revisions
    for event in events:
        reusable_before = (
            event['relation_to_direct'] in REUSABLE_RELATIONS
            and (event['family_id'], event['version']) in seen_reusable
        )
        row = await _post_event(
            client,
            provider,
            event,
            configuration,
            manifest,
            encoder=encoder,
            cosine_rows=cosine_rows,
            cosine_metadata=cosine_metadata,
            source_revisions={
                row.stable_id: row.source_revision for row in cosine_rows
            } if configuration['offline_cosine_candidates'] else None,
        )
        row['reusable_answer_preexisting'] = reusable_before
        rows.append(row)
        if event['relation_to_direct'] in REUSABLE_RELATIONS:
            seen_reusable.add((event['family_id'], event['version']))
    return rows


def _summarize(rows: list[dict]) -> dict:
    latencies = [row['client_wall_ms'] for row in rows]
    successful = [row for row in rows if row['http_status'] < 400]
    verified = [row for row in rows if row['reason'] == 'verified_hit']
    exact = [row for row in rows if row['reason'] == 'exact_hit']
    wrong_verified = [row for row in verified if not row['fact_correct']]
    useful_verified = [row for row in verified if row['fact_correct']]
    opportunities = [row for row in rows if row.get('reusable_answer_preexisting')]
    f1_values = [row['token_f1'] for row in successful]
    exact_matches = sum(bool(row['normalized_exact_match']) for row in successful)
    return {
        'request_count': len(rows),
        'errors': len(rows) - len(successful),
        'provider_calls': sum(row['provider_calls'] for row in rows),
        'exact_hits': len(exact),
        'verified_hits': len(verified),
        'wrong_verified_hits': len(wrong_verified),
        'wrong_verified_reuse_rate': (
            {'rate': len(wrong_verified) / len(verified),
             'wilson_95': wilson_interval(len(wrong_verified), len(verified))}
            if verified else 'undefined'
        ),
        'useful_verified_coverage': (
            {'successes': len(useful_verified), 'eligible_requests': len(opportunities),
             'rate': len(useful_verified) / len(opportunities),
             'wilson_95': wilson_interval(len(useful_verified), len(opportunities))}
            if opportunities else 'undefined'
        ),
        'normalized_exact_match': (
            {'successes': exact_matches, 'total': len(successful),
             'rate': exact_matches / len(successful),
             'wilson_95': wilson_interval(exact_matches, len(successful))}
            if successful else 'undefined'
        ),
        'mean_token_f1': statistics.fmean(f1_values) if f1_values else None,
        'client_latency_p50_ms': _percentile(latencies, 0.50),
        'client_latency_p95_ms': _percentile(latencies, 0.95),
        'total_client_seconds': sum(latencies) / 1000,
        'throughput_requests_per_second': (
            len(rows) / (sum(latencies) / 1000) if sum(latencies) else None
        ),
        'mean_prompt_tokens': (
            statistics.fmean(row['prompt_tokens'] for row in rows if isinstance(row['prompt_tokens'], int))
            if any(isinstance(row['prompt_tokens'], int) for row in rows) else None
        ),
        'offline_cosine_candidates': sum(row['offline_cosine_candidate'] is not None for row in rows),
        'cache_generation_tokens_avoided': {
            'replayed_requests': sum(
                row['provider_calls'] == 0 and row['reason'] in {'exact_hit', 'verified_hit'}
                for row in rows
            ),
            'prompt_tokens': sum(
                row['prompt_tokens'] for row in rows
                if row['provider_calls'] == 0 and row['reason'] in {'exact_hit', 'verified_hit'}
                and isinstance(row['prompt_tokens'], int)
            ),
            'completion_tokens': sum(
                row['completion_tokens'] for row in rows
                if row['provider_calls'] == 0 and row['reason'] in {'exact_hit', 'verified_hit'}
                and isinstance(row['completion_tokens'], int)
            ),
            'meaning': 'token usage retained with cached outputs; not counted as context compression',
        },
        'offline_cosine_same_family_top1': sum(
            row['offline_cosine_candidate'] is not None
            and row['offline_cosine_candidate']['family_id'] == row['family_id']
            for row in rows
        ),
    }


def _worst_failures_by_question(rows: list[dict], limit: int = 3) -> list[dict]:
    """Rank distinct blind questions, aggregating their repeated observations."""
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row['family_id'], row['version'], row['question_type'])].append(row)
    failures = []
    for key, observations in grouped.items():
        failed = [row for row in observations if not row['fact_correct'] or row['http_status'] >= 400]
        if not failed:
            continue
        representative = min(
            failed,
            key=lambda row: (row['fact_correct'], row['token_f1'], row['http_status'] < 400),
        )
        failures.append({
            **representative,
            'independent_question_key': {
                'family_id': key[0], 'version': key[1], 'question_type': key[2],
            },
            'failed_observations': len(failed),
            'evaluated_observations': len(observations),
            'failing_configurations': sorted({row['configuration'] for row in failed}),
            'distinct_failed_answers': sorted({row['answer'] or '' for row in failed}),
        })
    failures.sort(key=lambda row: (
        row['fact_correct'], row['token_f1'], row['http_status'] < 400,
        row['family_id'], row['version'], row['question_type'],
    ))
    return failures[:limit]


def _independent_family_quality(rows: list[dict]) -> list[dict]:
    """Collapse repeats and report answer quality at the rule-family level."""
    partitions = defaultdict(list)
    for row in rows:
        partitions[(row['configuration'], row['workload'], row['cache_state'])].append(row)
    summaries = []
    for (configuration, workload, cache_state), observations in sorted(partitions.items()):
        by_family_question = defaultdict(list)
        for row in observations:
            question_key = (row['family_id'], row['version'], row['question_type'], row['question'])
            by_family_question[(row['family_id'], question_key)].append(row)
        family_questions = defaultdict(list)
        disagreements = 0
        for (family_id, _), repeated in by_family_question.items():
            disagreements += len({row['answer'] for row in repeated}) > 1
            family_questions[family_id].append({
                'exact': all(row['normalized_exact_match'] for row in repeated),
                'fact_correct': all(row['fact_correct'] for row in repeated),
                'observations': len(repeated),
            })
        exact_families = sum(all(item['exact'] for item in questions)
                             for questions in family_questions.values())
        fact_families = sum(all(item['fact_correct'] for item in questions)
                            for questions in family_questions.values())
        total_families = len(family_questions)
        summaries.append({
            'configuration': configuration,
            'workload': workload,
            'cache_state': cache_state,
            'independent_families': total_families,
            'unique_question_variants': len(by_family_question),
            'repeated_output_disagreements': disagreements,
            'all_questions_exact_match_families': {
                'successes': exact_families,
                'total': total_families,
                'rate': exact_families / total_families if total_families else 'undefined',
                'wilson_95': wilson_interval(exact_families, total_families),
            },
            'all_questions_fact_correct_families': {
                'successes': fact_families,
                'total': total_families,
                'rate': fact_families / total_families if total_families else 'undefined',
                'wilson_95': wilson_interval(fact_families, total_families),
            },
            'repeats_collapsed_for_family_rate': True,
        })
    return summaries


async def _fixture_concurrency_control() -> dict:
    results = {}
    question = 'What is the interactive login idle limit for users?'
    for mode in ('off', 'exact'):
        provider = FixtureProvider(delay=0.03)
        with tempfile.TemporaryDirectory(prefix=f'aether-t15-fixture-{mode}-') as temporary:
            cache = ExactCache(Path(temporary) / 'cache.sqlite') if mode == 'exact' else None
            app = create_app(
                provider,
                credentials={'t15-fixture': ('cedar-public', 't15-fixture', False)},
                cache=cache,
                timeout=5,
                capacity=32,
            )
            scope = fingerprint(('cedar-public', 't15-fixture'))
            bursts = []
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=('127.0.0.1', 12345)),
                base_url='http://aether.local', timeout=5,
            ) as client:
                for burst in range(3):
                    if cache is not None:
                        cache.clear(scope)
                    calls_before = provider.calls
                    started = time.perf_counter()
                    responses = await asyncio.gather(*[
                        client.post(
                            '/v1/chat/completions',
                            json={'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': question}],
                                  'temperature': 0, 'max_tokens': 32},
                            headers={'Authorization': 'Bearer t15-fixture', 'X-Aether-Corpus': 'v1',
                                     'X-Aether-Mode': mode},
                        ) for _ in range(20)
                    ])
                    bursts.append({
                        'burst': burst,
                        'requests': len(responses),
                        'provider_calls': provider.calls - calls_before,
                        'errors': sum(response.status_code != 200 for response in responses),
                        'wall_ms': (time.perf_counter() - started) * 1000,
                    })
            results[mode] = bursts
    return {
        'scope': 'fixture-only; not mixed with real-model measurements',
        'bursts': results,
        'expected_provider_calls_per_burst': {'off': 20, 'exact': 1},
    }


async def run_evaluation(manifest: dict, lock: dict, dataset: dict, validation: dict) -> dict:
    model_root = Path(os.environ.get('AETHER_MODEL_ROOT') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models')
    provider = LocalLlamaProvider(
        model_root / 'qwen2.5-1.5b-instruct-q4_k_m.gguf',
        n_ctx=manifest['model']['n_ctx'],
        n_threads=manifest['model']['n_threads'],
        n_gpu_layers=manifest['model']['n_gpu_layers'],
    )
    if not provider.ready or provider.cache_identity is None:
        raise RuntimeError(provider.readiness_error or 'Pinned local provider identity is unavailable.')
    if provider.cache_identity.get('model_sha256') != manifest['model']['model_sha256']:
        raise RuntimeError('Loaded Qwen model identity differs from the frozen manifest.')
    encoder = FastEmbedSentenceEncoder(model_root / 'all-MiniLM-L6-v2', threads=manifest['retrieval_and_verification']['encoder_threads'])
    predictor = OnnxNliPredictor(
        model_root / 'nli-deberta-v3-xsmall',
        threads=manifest['retrieval_and_verification']['verifier_threads'],
    )
    policy = manifest['retrieval_and_verification']
    runtime_identity = validate_runtime_identity(provider, encoder, predictor, manifest)
    verifier = PairVerifier(
        predictor,
        cosine_threshold=policy['cosine_threshold'],
        entailment_threshold=policy['bidirectional_entailment_threshold'],
        contradiction_ceiling=policy['contradiction_ceiling'],
        allowed_topics=tuple(manifest['evaluation_data']['topic_vocabulary']),
    )
    documents = build_documents(dataset)
    full_prompt_tokens = _full_prompt_token_counts(provider, documents, manifest, dataset)
    workloads = build_workloads(dataset, manifest)
    credentials = {'t15-eval': ('t15-blind', 't15-evaluation', False)}
    cache_scope = fingerprint(('t15-blind', 't15-evaluation'))
    all_rows = []
    per_run = []
    starts = time.time()
    gpu_memory_before = _nvidia_memory_used_mib()

    with tempfile.TemporaryDirectory(prefix='aether-t15-real-') as temporary:
        for config_index, configuration in enumerate(manifest['configurations']):
            mode, compression, cache_kind = _config_response_settings(configuration)
            cache = None
            if cache_kind == 'exact':
                cache = ExactCache(Path(temporary) / f'{config_index}-cache.sqlite', ttl=manifest['gateway']['cache_ttl_seconds'])
            elif cache_kind == 'no_reuse':
                cache = NoReuseCache()
            app = create_app(
                provider,
                credentials=credentials,
                cache=cache,
                timeout=manifest['model']['request_timeout_seconds'],
                capacity=manifest['gateway']['request_capacity'],
                semantic_encoder=encoder,
                semantic_verifier=verifier,
                compression_documents=documents,
                compression_encoder=encoder,
                compression_prompt_budget_tokens=manifest['compression']['prompt_budget_tokens'],
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=('127.0.0.1', 12345)),
                base_url='http://aether.local', timeout=manifest['model']['request_timeout_seconds'],
            ) as client:
                ready = (await client.get('/ready')).json()
                if ready.get('provider') != 'ready' or ready.get('compression') != 'ready':
                    raise RuntimeError(f'Configured T15 dependencies are not ready for {configuration["id"]}: {ready}')
                warmup = CompletionRequest(
                    'v1',
                    manifest['gateway']['system_instruction'],
                    'Reply with one word: warmup.',
                    manifest['model']['temperature'],
                    8,
                )
                await provider.complete_chat(warmup)

                for workload_name, events in workloads.items():
                    cache_enabled = cache_kind == 'exact'
                    state_specs = ('cold', 'warm') if cache_enabled else ('not_applicable',)
                    for cache_state in state_specs:
                        print(
                            f"T15 config={configuration['id']} workload={workload_name} state={cache_state}",
                            flush=True,
                        )
                        if cache_state == 'warm':
                            cache.clear(cache_scope)
                            await _run_trace(
                                client, provider, events, configuration, manifest,
                                encoder=encoder, documents=documents,
                                warm_families={(event['family_id'], event['version'])
                                               for event in events if event['relation_to_direct'] in REUSABLE_RELATIONS},
                            )
                        for repetition in range(manifest['repetitions']['measured_repeats']):
                            if cache_state == 'cold':
                                cache.clear(cache_scope)
                            before = provider.calls
                            rows = await _run_trace(
                                client, provider, events, configuration, manifest,
                                encoder=encoder, documents=documents,
                                warm_families={(event['family_id'], event['version'])
                                               for event in events if event['relation_to_direct'] in REUSABLE_RELATIONS}
                                               if cache_state == 'warm' else None,
                            )
                            calls = provider.calls - before
                            for row in rows:
                                row.update({
                                    'configuration': configuration['id'],
                                    'workload': workload_name,
                                    'cache_state': cache_state,
                                    'repetition': repetition,
                                })
                            all_rows.extend(rows)
                            per_run.append({
                                'configuration': configuration['id'],
                                'workload': workload_name,
                                'cache_state': cache_state,
                                'repetition': repetition,
                                'provider_calls': calls,
                                'summary': _summarize(rows),
                            })

    fixture_concurrency = await _fixture_concurrency_control()
    expected_calls = manifest['fixture_concurrency_control']['expected_provider_calls_per_burst']
    for mode, bursts in fixture_concurrency['bursts'].items():
        for burst in bursts:
            if burst['errors'] != 0 or burst['provider_calls'] != expected_calls[mode]:
                raise RuntimeError(f'Fixture coalescing control failed for mode={mode}: {burst}')
    ended = time.time()
    memory = _memory_snapshot()
    gpu_memory_after = _nvidia_memory_used_mib()

    aggregate = []
    groups = defaultdict(list)
    for row in all_rows:
        groups[(row['configuration'], row['workload'], row['cache_state'])].append(row)
    for key, rows in sorted(groups.items()):
        summary = _summarize(rows)
        summary.update({'configuration': key[0], 'workload': key[1], 'cache_state': key[2]})
        aggregate.append(summary)

    baseline_calls = {
        workload: sum(run['provider_calls'] for run in per_run
                      if run['configuration'] == 'baseline' and run['workload'] == workload)
        for workload in workloads
    }
    for summary in aggregate:
        baseline = baseline_calls[summary['workload']]
        summary['matched_baseline_provider_calls'] = baseline
        summary['call_avoidance'] = (
            {'calls_avoided': baseline - summary['provider_calls'],
             'rate': 1 - summary['provider_calls'] / baseline}
            if baseline else 'undefined'
        )

    baseline_prompt_tokens = defaultdict(int)
    for row in all_rows:
        if row['configuration'] == 'baseline' and isinstance(row['prompt_tokens'], int):
            baseline_prompt_tokens[(row['workload'], row['repetition'], row['event_id'])] = row['prompt_tokens']
    for summary in aggregate:
        relevant = [row for row in all_rows
                    if row['configuration'] == summary['configuration']
                    and row['workload'] == summary['workload']
                    and row['cache_state'] == summary['cache_state']]
        paired_original = []
        paired_observed = []
        for row in relevant:
            baseline = baseline_prompt_tokens.get((row['workload'], row['repetition'], row['event_id']))
            if (row['provider_calls'] > 0 and isinstance(baseline, int)
                    and isinstance(row['prompt_tokens'], int)):
                paired_original.append(baseline)
                paired_observed.append(row['prompt_tokens'])
        original_sum = sum(paired_original)
        observed_sum = sum(paired_observed)
        summary['paired_prompt_tokens'] = {
            'matched_requests': len(paired_original),
            'original': original_sum,
            'observed': observed_sum,
            'tokens_avoided_by_context_selection': original_sum - observed_sum,
            'compression_reduction': (1 - observed_sum / original_sum) if original_sum else 'undefined',
            'cache_savings_excluded': True,
        }

    outcome_groups = defaultdict(list)
    for row in all_rows:
        outcome_groups[(row['configuration'], row['workload'], row['event_id'])].append(row)
    outcomes = []
    for key, observations in outcome_groups.items():
        bad = [row for row in observations if not row['fact_correct'] or row['http_status'] >= 400]
        representative = min(
            bad or observations,
            key=lambda row: (row['fact_correct'], row['token_f1'], row['http_status'] < 400),
        )
        outcomes.append({
            **representative,
            'configuration': key[0],
            'workload': key[1],
            'repeat_observations': len(observations),
            'failed_observations': len(bad),
        })
    worst = _worst_failures_by_question(all_rows, limit=3)
    manual_review = [
        outcome for outcome in outcomes
        if outcome['question_type'] in {'exception', 'near_miss'} or outcome['failed_observations']
    ]
    report = {
        'ticket': 'T15',
        'configuration_manifest_sha256': lock['manifest_sha256'],
        'blind_dataset_sha256': lock['dataset_sha256'],
        'configuration_commit': lock['configuration_commit'],
        'runner_base_commit': subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip(),
        'runner_source_sha256': _sha256_bytes(Path(__file__).read_bytes()),
        'started_unix_seconds': starts,
        'ended_unix_seconds': ended,
        'duration_seconds': ended - starts,
        'dataset_validation': validation,
        'model_identity': provider.cache_identity,
        'validated_runtime_identity': runtime_identity,
        'environment': manifest['environment'],
        'full_prompt_token_counts_by_version': full_prompt_tokens,
        'configuration_count': len(manifest['configurations']),
        'workload_count': len(workloads),
        'measured_repeats': manifest['repetitions']['measured_repeats'],
        'aggregate': aggregate,
        'independent_family_quality': _independent_family_quality(all_rows),
        'per_run': per_run,
        'raw_observations': all_rows,
        'fixture_concurrency_control': fixture_concurrency,
        'memory': memory,
        'nvidia_smi_memory_used_mib_before': gpu_memory_before,
        'nvidia_smi_memory_used_mib_after': gpu_memory_after,
        'gpu_memory_measurement_scope': 'system-level nvidia-smi; GPU execution disabled by n_gpu_layers=0',
        'worst_three_failures': worst,
        'manual_review_cases': manual_review,
        'limitations': [
            'The blind set is fresh and independently authored but synthetic and not human-reviewed.',
            'Twenty independent rule families remain a small sample; repetitions are not independent examples.',
            'The prior Cedar holdout was excluded and no threshold was tuned on this dataset.',
            'The real-model evaluation used the pinned CPU provider; GPU was disabled.',
            'Coalescing is measured in a separate FixtureProvider control only.',
        ],
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-only', action='store_true', help='verify the committed lock and dataset schema without loading models')
    parser.add_argument('--output', default='project/t15-evaluation-evidence.json',
                        help='evidence filename under project/ (default: project/t15-evaluation-evidence.json)')
    args = parser.parse_args()
    project_dir = ROOT / 'project'
    output = (ROOT / args.output).resolve()
    if output.parent != project_dir.resolve():
        parser.error('--output must be a filename directly under project/')
    manifest, lock, dataset = load_locked_inputs(project_dir)
    validation = validate_dataset(dataset, manifest)
    if args.validate_only:
        print(json.dumps({'status': 'valid', 'lock_status': lock['status'], **validation}, indent=2))
        return
    report = asyncio.run(run_evaluation(manifest, lock, dataset, validation))
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({
        'status': 'complete',
        'evidence': str(output.relative_to(ROOT)),
        'duration_seconds': report['duration_seconds'],
        'configurations': report['configuration_count'],
        'workloads': report['workload_count'],
        'observations': len(report['raw_observations']),
        'worst_failures': len(report['worst_three_failures']),
    }, indent=2))


if __name__ == '__main__':
    main()
