"""Compare full, contiguous-head and evidence-aware Cedar prompts on Qwen."""
import asyncio
import json
import os
from importlib.metadata import version
from pathlib import Path
import platform
import sys
import time

from aether.compression import compress_context, full_context, head_context, Passage
from aether.cedar import RULES
from aether.providers import CompletionRequest
from aether.providers.local import LocalLlamaProvider
from aether.retrieval.encoder import (
    FastEmbedSentenceEncoder,
    MODEL_LICENSE as EMBEDDING_LICENSE,
    MODEL_NAME as EMBEDDING_MODEL,
    MODEL_REVISION as EMBEDDING_REVISION,
)
from download_local_model import MODELS


MODEL = MODELS['1.5b']
OUTPUT_RESERVE_TOKENS = 64
PROMPT_BUDGET_TOKENS = 320


def model_root() -> Path:
    configured = os.environ.get('AETHER_MODEL_ROOT')
    if configured:
        return Path(configured).expanduser()
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'


def cedar_passages(version: str = 'v1') -> tuple[Passage, ...]:
    """Build stable main-rule and exception passages with explicit links.

    The exception paragraphs follow every main rule in source order, which
    creates the late-exception near-miss required by T09.
    """
    mains = []
    exceptions = []
    for index, rule in enumerate(RULES):
        group = rule['id']
        passage_id = rule['passage_ids'][version]
        main = f"For {rule['subject']}, {rule['topic']} is {rule['values'][version]}."
        exception_value = rule['exception_value']
        if version == 'v2' and rule['id'] == 'gpu_staff':
            exception_value = '3 hours'
        exception = f"For {rule['exception_subject']}, it is {exception_value}."
        mains.append(Passage(passage_id, main, index, group))
        exceptions.append(Passage(f'{passage_id}.exception', exception, len(RULES) + index, group))
    return tuple((*mains, *exceptions))


def normalize(text: str) -> str:
    return ' '.join(text.casefold().split())


async def run_variant(provider, variant, expected: str, original_question: str):
    counted = provider.count_prompt_tokens(variant.request)
    started = time.perf_counter()
    result = await provider.complete_chat(variant.request)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if counted != result.prompt_tokens:
        raise RuntimeError(
            f'Prompt counter mismatch for {variant.strategy}: counted {counted}, '
            f'llama.cpp reported {result.prompt_tokens}.'
        )
    return {
        'strategy': variant.strategy,
        'selected_passage_ids': list(variant.passage_ids),
        'prompt_tokens_counted_before_inference': counted,
        'prompt_tokens_reported_by_llama_cpp': result.prompt_tokens,
        'output_reserve_tokens': variant.output_reserve_tokens,
        'context_limit_tokens': variant.context_limit_tokens,
        'within_prompt_budget': variant.meets_prompt_budget,
        'question': variant.request.question,
        'question_unchanged': variant.request.question == original_question,
        'system_instructions_preserved': variant.request.system.startswith(
            'Use only the supplied versioned Cedar handbook evidence.'
        ),
        'answer': result.text,
        'expected_answer': expected,
        'expected_answer_observed': expected.casefold() in result.text.casefold(),
        'finish_reason': result.finish_reason,
        'completion_tokens': result.completion_tokens,
        'elapsed_ms': round(elapsed_ms, 1),
    }


async def run() -> dict:
    root = model_root()
    provider = LocalLlamaProvider(
        root / MODEL['filename'], n_ctx=2048, n_gpu_layers=0, n_threads=4,
    )
    if not provider.ready:
        raise SystemExit(provider.readiness_error)
    encoder = FastEmbedSentenceEncoder(root / 'all-MiniLM-L6-v2')
    passages = cedar_passages('v1')
    instructions = 'Use only the supplied versioned Cedar handbook evidence.'
    cases = [
        {
            'case': 'early rule with late linked exception',
            'question': 'What is the GPU reservation for students?',
            'expected': '2 hours',
            'required_ids': ['v1.gpu_student', 'v1.gpu_student.exception'],
        },
        {
            'case': 'late rule and later exception',
            'question': 'What is the maintenance notice for planned maintenance?',
            'expected': '48 hours',
            'required_ids': ['v1.maintenance', 'v1.maintenance.exception'],
        },
    ]
    observations = []
    for case in cases:
        request = CompletionRequest(
            version='v1',
            system=instructions,
            question=case['question'],
            temperature=0,
            max_tokens=OUTPUT_RESERVE_TOKENS,
        )
        full = full_context(
            request, passages, token_counter=provider,
            context_limit_tokens=provider.context_size,
            prompt_budget_tokens=PROMPT_BUDGET_TOKENS,
        )
        head = head_context(
            request, passages, token_counter=provider,
            prompt_budget_tokens=PROMPT_BUDGET_TOKENS,
            context_limit_tokens=provider.context_size,
        )
        compressed = compress_context(
            request, passages, encoder=encoder, token_counter=provider,
            prompt_budget_tokens=PROMPT_BUDGET_TOKENS,
            context_limit_tokens=provider.context_size,
        )
        variants = []
        for variant in (full, head, compressed):
            variants.append(await run_variant(provider, variant, case['expected'], case['question']))
        by_strategy = {item['strategy']: item for item in variants}
        compressed_observation = by_strategy[compressed.strategy]
        full_observation = by_strategy['full']
        compressed_ids = set(compressed_observation['selected_passage_ids'])
        observations.append({
            'case': case['case'],
            'question': case['question'],
            'expected': case['expected'],
            'required_linked_passages_present': set(case['required_ids']).issubset(compressed_ids),
            'compressed_answer_matches_full': normalize(compressed_observation['answer']) == normalize(full_observation['answer']),
            'token_savings_fraction_vs_full': round(
                1 - compressed_observation['prompt_tokens_reported_by_llama_cpp'] /
                full_observation['prompt_tokens_reported_by_llama_cpp'], 4,
            ),
            'variants': variants,
        })
    return {
        'ticket': 'T09',
        'environment': {
            'platform': platform.platform(),
            'python': sys.version.split()[0],
            'runtime': f"llama-cpp-python {version('llama-cpp-python')}",
            'backend': 'CPU; n_gpu_layers=0; n_ctx=2048; n_threads=4',
        },
        'generation_model': {
            'name': MODEL['repository'],
            'revision': MODEL['revision'],
            'file': MODEL['filename'],
            'sha256': MODEL['sha256'],
            'license': 'Apache-2.0',
        },
        'embedding_model': {
            'name': EMBEDDING_MODEL,
            'revision': EMBEDDING_REVISION,
            'license': EMBEDDING_LICENSE,
            'dimension': encoder.dimension,
        },
        'bm25': {
            'library': 'bm25s',
            'version': version('bm25s'),
            'method': 'lucene',
            'bm25_weight': 0.5,
            'embedding_weight': 0.5,
            'diversity_penalty': 0.2,
        },
        'context_policy': {
            'context_limit_tokens': provider.context_size,
            'output_reserve_tokens': OUTPUT_RESERVE_TOKENS,
            'prompt_budget_tokens': PROMPT_BUDGET_TOKENS,
            'token_count_source': 'llama.cpp chat formatter and GGUF tokenizer; counts verified against usage for every generated variant',
        },
        'source': {
            'corpus': 'public synthetic Cedar v1',
            'source_rules': len(RULES),
            'passages': len(passages),
            'linked_rule_and_exception_groups': len(RULES),
            'exceptions_placed_after_all_main_rules': True,
        },
        'observations': observations,
        'limitations': [
            'Two curated public fixture questions are a smoke comparison, not an answer-quality benchmark.',
            'The local model ran on CPU; no cache savings or model-quality generalisation is claimed.',
        ],
    }


def main() -> None:
    print(json.dumps(asyncio.run(run()), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
