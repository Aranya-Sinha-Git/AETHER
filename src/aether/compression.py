"""Evidence-aware context selection with exact provider prompt accounting."""
from dataclasses import dataclass, replace
import importlib.util
import math
import re
from typing import Mapping, Protocol, Sequence

import numpy as np

from aether.providers import CompletionRequest


class ContextBudgetExceeded(ValueError):
    """The prompt and its output reserve cannot fit the configured context."""

    def __init__(self, *, prompt_tokens: int, output_reserve_tokens: int, context_limit_tokens: int):
        self.prompt_tokens = prompt_tokens
        self.output_reserve_tokens = output_reserve_tokens
        self.context_limit_tokens = context_limit_tokens
        super().__init__(
            f'Prompt needs {prompt_tokens} input tokens plus {output_reserve_tokens} reserved output '
            f'tokens; context limit is {context_limit_tokens}.'
        )


class CompressionUnavailable(RuntimeError):
    """A pinned retrieval dependency or a valid encoder result is unavailable."""


@dataclass(frozen=True)
class Passage:
    passage_id: str
    text: str
    order: int
    link_group: str | None = None

    def __post_init__(self):
        if not isinstance(self.passage_id, str) or not self.passage_id.strip():
            raise ValueError('passage_id must be a nonempty string')
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError('passage text must be nonempty')
        if isinstance(self.order, bool) or not isinstance(self.order, int) or self.order < 0:
            raise ValueError('passage order must be a nonnegative integer')
        if self.link_group is not None and (
            not isinstance(self.link_group, str) or not self.link_group.strip()
        ):
            raise ValueError('link_group must be a nonempty string or None')


@dataclass(frozen=True)
class PromptVariant:
    request: CompletionRequest
    strategy: str
    passage_ids: tuple[str, ...]
    prompt_tokens: int
    output_reserve_tokens: int
    context_limit_tokens: int
    prompt_budget_tokens: int
    relevance_scores: tuple[tuple[str, float], ...] = ()

    @property
    def fits_context(self) -> bool:
        return self.prompt_tokens + self.output_reserve_tokens <= self.context_limit_tokens

    @property
    def meets_prompt_budget(self) -> bool:
        return self.prompt_tokens <= self.prompt_budget_tokens


class PromptTokenCounter(Protocol):
    def count_prompt_tokens(self, request: CompletionRequest) -> int: ...


class SentenceEncoder(Protocol):
    dimension: int

    def encode(self, texts: Sequence[str]) -> np.ndarray: ...


_PARAGRAPH_BREAK = re.compile(r'\n\s*\n+')
_HEADING = re.compile(r'^#{1,6}\s+.+$')
_DEFAULT_EVIDENCE_HEADER = 'Reference evidence (preserve its conditions and exceptions):'


def bm25s_available() -> bool:
    """Report whether the optional BM25S dependency can be imported."""
    try:
        return importlib.util.find_spec('bm25s') is not None
    except (ImportError, ValueError):
        return False


def split_paragraphs(
    document_id: str,
    text: str,
    *,
    passage_ids: Sequence[str] | None = None,
    links: Mapping[str, str] | None = None,
) -> tuple[Passage, ...]:
    """Split one designated document into ordered passages with stable IDs.

    A standalone Markdown heading is joined to the following paragraph. Links
    are explicit source metadata; the splitter never guesses exception scope.
    """
    if not isinstance(document_id, str) or not document_id.strip():
        raise ValueError('document_id must be a nonempty string')
    if not isinstance(text, str) or not text.strip():
        raise ValueError('document text must be nonempty')
    blocks = [block.strip() for block in _PARAGRAPH_BREAK.split(text.replace('\r\n', '\n')) if block.strip()]
    paragraphs: list[str] = []
    pending_heading = None
    for block in blocks:
        if pending_heading is not None:
            paragraphs.append(pending_heading + '\n' + block)
            pending_heading = None
        elif _HEADING.fullmatch(block):
            pending_heading = block
        else:
            paragraphs.append(block)
    if pending_heading is not None:
        paragraphs.append(pending_heading)
    if passage_ids is None:
        ids = tuple(f'{document_id}.p{index + 1:04d}' for index in range(len(paragraphs)))
    else:
        ids = tuple(passage_ids)
        if len(ids) != len(paragraphs):
            raise ValueError('passage_ids must contain one ID per paragraph')
    if any(not isinstance(value, str) or not value.strip() for value in ids) or len(set(ids)) != len(ids):
        raise ValueError('passage IDs must be nonempty and unique')
    link_map = dict(links or {})
    if set(link_map) - set(ids):
        raise ValueError('links contain IDs that are not in this document')
    return tuple(
        Passage(passage_id, paragraph, index, link_map.get(passage_id))
        for index, (passage_id, paragraph) in enumerate(zip(ids, paragraphs))
    )


def compose_context_request(
    request: CompletionRequest,
    passages: Sequence[Passage],
    *,
    evidence_header: str = _DEFAULT_EVIDENCE_HEADER,
) -> CompletionRequest:
    """Append selected, source-labelled evidence while retaining the request."""
    if not isinstance(evidence_header, str) or not evidence_header.strip():
        raise ValueError('evidence_header must be nonempty')
    ordered = _ordered_passages(passages)
    evidence = '\n\n'.join(f'[{item.passage_id}] {item.text}' for item in ordered)
    instruction = request.system or ''
    if instruction:
        system = f'{instruction}\n\n{evidence_header}\n{evidence}' if evidence else instruction
    else:
        system = f'{evidence_header}\n{evidence}' if evidence else ''
    return replace(request, system=system)


def full_context(
    request: CompletionRequest,
    passages: Sequence[Passage],
    *,
    token_counter: PromptTokenCounter,
    context_limit_tokens: int,
    prompt_budget_tokens: int | None = None,
) -> PromptVariant:
    """Count the complete evidence context using the generation tokenizer."""
    ordered = _ordered_passages(passages)
    target_budget = (
        context_limit_tokens - request.max_tokens
        if prompt_budget_tokens is None else prompt_budget_tokens
    )
    _validate_budget(request, target_budget, context_limit_tokens)
    composed = compose_context_request(request, ordered)
    tokens = _count(token_counter, composed)
    _check_context(tokens, request.max_tokens, context_limit_tokens)
    return PromptVariant(
        composed, 'full', tuple(item.passage_id for item in ordered), tokens,
        request.max_tokens, context_limit_tokens, target_budget,
    )


def head_context(
    request: CompletionRequest,
    passages: Sequence[Passage],
    *,
    token_counter: PromptTokenCounter,
    prompt_budget_tokens: int,
    context_limit_tokens: int,
) -> PromptVariant:
    """Build a deterministic contiguous head baseline without text truncation."""
    ordered = _ordered_passages(passages)
    _validate_budget(request, prompt_budget_tokens, context_limit_tokens)
    base = compose_context_request(request, ())
    base_tokens = _count(token_counter, base)
    _check_context(base_tokens, request.max_tokens, context_limit_tokens)
    selected: list[Passage] = []
    for item in ordered:
        trial = [*selected, item]
        tokens = _count(token_counter, compose_context_request(request, trial))
        if tokens > prompt_budget_tokens:
            break
        selected = trial
    if not selected:
        raise ContextBudgetExceeded(
            prompt_tokens=base_tokens + 1,
            output_reserve_tokens=request.max_tokens,
            context_limit_tokens=context_limit_tokens,
        )
    final_request = compose_context_request(request, selected)
    final_tokens = _count(token_counter, final_request)
    _check_context(final_tokens, request.max_tokens, context_limit_tokens)
    return PromptVariant(
        final_request, 'head', tuple(item.passage_id for item in selected), final_tokens,
        request.max_tokens, context_limit_tokens, prompt_budget_tokens,
    )


def compress_context(
    request: CompletionRequest,
    passages: Sequence[Passage],
    *,
    encoder: SentenceEncoder,
    token_counter: PromptTokenCounter,
    prompt_budget_tokens: int,
    context_limit_tokens: int,
    diversity_penalty: float = 0.2,
) -> PromptVariant:
    """Select evidence groups with equal BM25 and cosine weights.

    Groups are selected atomically, then restored to source order. Every trial
    is counted with the generation provider's full chat template and the
    request's max_tokens is reserved from the context window.
    """
    ordered = _ordered_passages(passages)
    _validate_budget(request, prompt_budget_tokens, context_limit_tokens)
    if (
        isinstance(diversity_penalty, bool)
        or not isinstance(diversity_penalty, (int, float))
        or not math.isfinite(diversity_penalty)
        or not 0 <= diversity_penalty <= 1
    ):
        raise ValueError('diversity_penalty must be finite and between zero and one')
    if not ordered:
        raise ValueError('at least one evidence passage is required')

    full_request = compose_context_request(request, ordered)
    full_tokens = _count(token_counter, full_request)
    base_tokens = _count(token_counter, compose_context_request(request, ()))
    _check_context(base_tokens, request.max_tokens, context_limit_tokens)
    if full_tokens <= prompt_budget_tokens:
        return PromptVariant(
            full_request, 'full', tuple(item.passage_id for item in ordered), full_tokens,
            request.max_tokens, context_limit_tokens, prompt_budget_tokens,
        )
    if base_tokens > prompt_budget_tokens:
        if full_tokens + request.max_tokens <= context_limit_tokens:
            return PromptVariant(
                full_request, 'full_fallback', tuple(item.passage_id for item in ordered), full_tokens,
                request.max_tokens, context_limit_tokens, prompt_budget_tokens,
            )
        raise ContextBudgetExceeded(
            prompt_tokens=base_tokens,
            output_reserve_tokens=request.max_tokens,
            context_limit_tokens=min(context_limit_tokens, prompt_budget_tokens + request.max_tokens),
        )

    relevance, vectors = _relevance_scores(request.question, ordered, encoder)
    grouped: dict[str, list[Passage]] = {}
    for item in ordered:
        group = item.link_group or f'passage:{item.passage_id}'
        grouped.setdefault(group, []).append(item)
    group_items = sorted(
        grouped.items(),
        key=lambda pair: (min(item.order for item in pair[1]), pair[0]),
    )
    selected: list[Passage] = []
    selected_vectors: list[np.ndarray] = []
    remaining = list(group_items)
    while remaining:
        fitting = []
        for group_id, members in remaining:
            trial = _ordered_passages((*selected, *members))
            trial_tokens = _count(token_counter, compose_context_request(request, trial))
            if trial_tokens > prompt_budget_tokens:
                continue
            member_indices = [ordered.index(member) for member in members]
            group_relevance = max(relevance[index] for index in member_indices)
            redundancy = 0.0
            if selected_vectors:
                redundancy = max(
                    0.0,
                    max(float(vectors[index] @ prior) for index in member_indices for prior in selected_vectors),
                )
            mmr = group_relevance - float(diversity_penalty) * redundancy
            fitting.append((mmr, min(item.order for item in members), group_id, members, member_indices))
        if not fitting:
            break
        _, _, chosen_id, members, member_indices = min(
            fitting, key=lambda item: (-item[0], item[1], item[2]),
        )
        selected.extend(members)
        selected_vectors.extend(vectors[index] for index in member_indices)
        remaining = [(group_id, items) for group_id, items in remaining if group_id != chosen_id]

    if not selected:
        if full_tokens + request.max_tokens <= context_limit_tokens:
            return PromptVariant(
                full_request, 'full_fallback', tuple(item.passage_id for item in ordered), full_tokens,
                request.max_tokens, context_limit_tokens, prompt_budget_tokens,
            )
        raise ContextBudgetExceeded(
            prompt_tokens=full_tokens,
            output_reserve_tokens=request.max_tokens,
            context_limit_tokens=context_limit_tokens,
        )

    selected_ordered = _ordered_passages(selected)
    final_request = compose_context_request(request, selected_ordered)
    final_tokens = _count(token_counter, final_request)
    if final_tokens > prompt_budget_tokens:
        raise ContextBudgetExceeded(
            prompt_tokens=final_tokens,
            output_reserve_tokens=request.max_tokens,
            context_limit_tokens=prompt_budget_tokens + request.max_tokens,
        )
    if final_tokens > full_tokens:
        if full_tokens + request.max_tokens <= context_limit_tokens:
            return PromptVariant(
                full_request, 'full_fallback', tuple(item.passage_id for item in ordered), full_tokens,
                request.max_tokens, context_limit_tokens, prompt_budget_tokens,
            )
        raise ContextBudgetExceeded(
            prompt_tokens=final_tokens,
            output_reserve_tokens=request.max_tokens,
            context_limit_tokens=context_limit_tokens,
        )
    return PromptVariant(
        final_request, 'bm25_diversity', tuple(item.passage_id for item in selected_ordered), final_tokens,
        request.max_tokens, context_limit_tokens, prompt_budget_tokens,
        tuple((item.passage_id, float(relevance[index])) for index, item in enumerate(ordered)),
    )


def _ordered_passages(passages: Sequence[Passage]) -> tuple[Passage, ...]:
    values = tuple(passages)
    if any(not isinstance(item, Passage) for item in values):
        raise TypeError('passages must contain Passage instances')
    ids = [item.passage_id for item in values]
    orders = [item.order for item in values]
    if len(set(ids)) != len(ids) or len(set(orders)) != len(orders):
        raise ValueError('passage IDs and source orders must be unique')
    return tuple(sorted(values, key=lambda item: item.order))


def _validate_budget(request: CompletionRequest, prompt_budget_tokens: int, context_limit_tokens: int) -> None:
    if isinstance(prompt_budget_tokens, bool) or not isinstance(prompt_budget_tokens, int) or prompt_budget_tokens < 1:
        raise ValueError('prompt_budget_tokens must be a positive integer')
    if isinstance(context_limit_tokens, bool) or not isinstance(context_limit_tokens, int) or context_limit_tokens < 1:
        raise ValueError('context_limit_tokens must be a positive integer')
    if isinstance(request.max_tokens, bool) or not isinstance(request.max_tokens, int) or request.max_tokens < 1:
        raise ValueError('request max_tokens must be a positive integer')
    if prompt_budget_tokens + request.max_tokens > context_limit_tokens:
        raise ValueError('prompt budget plus reserved output exceeds the context limit')


def _check_context(prompt_tokens: int, output_reserve: int, context_limit: int) -> None:
    if isinstance(context_limit, bool) or not isinstance(context_limit, int) or context_limit < 1:
        raise ValueError('context_limit_tokens must be a positive integer')
    if prompt_tokens + output_reserve > context_limit:
        raise ContextBudgetExceeded(
            prompt_tokens=prompt_tokens,
            output_reserve_tokens=output_reserve,
            context_limit_tokens=context_limit,
        )


def _count(counter: PromptTokenCounter, request: CompletionRequest) -> int:
    value = counter.count_prompt_tokens(request)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CompressionUnavailable('Prompt token counter returned an invalid token count.')
    return value


def _relevance_scores(question: str, passages: Sequence[Passage], encoder: SentenceEncoder):
    try:
        import bm25s
    except ImportError as exc:
        raise CompressionUnavailable(
            'BM25S is unavailable; install the optional compression extra (see docs/DEVELOPMENT.md).'
        ) from exc
    if not isinstance(question, str) or not question.strip():
        raise ValueError('question must be nonempty')
    texts = [item.text for item in passages]
    try:
        from bm25s.tokenization import Tokenizer

        tokenizer = Tokenizer(stopwords='english')
        corpus_tokens = tokenizer.tokenize(texts, update_vocab=True, show_progress=False)
        query_tokens = tokenizer.tokenize([question], update_vocab=False, show_progress=False)
        retriever = bm25s.BM25(method='lucene', k1=1.2, b=0.75)
        retriever.index(corpus_tokens, show_progress=False)
        results = retriever.retrieve(query_tokens, k=len(passages), show_progress=False)
        raw = np.zeros(len(passages), dtype=np.float64)
        for index, score in zip(results.documents[0], results.scores[0]):
            if 0 <= int(index) < len(passages):
                raw[int(index)] = float(score)
    except (RuntimeError, TypeError, ValueError, IndexError) as exc:
        raise CompressionUnavailable(f'BM25 scoring failed ({type(exc).__name__}).') from exc
    if raw.shape != (len(passages),) or not np.isfinite(raw).all():
        raise CompressionUnavailable('BM25S returned invalid passage scores.')
    low = float(raw.min())
    high = float(raw.max())
    lexical = (raw - low) / (high - low) if high > low else np.zeros_like(raw)

    try:
        vectors = np.asarray(encoder.encode([question, *texts]), dtype=np.float64)
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        raise CompressionUnavailable(f'Sentence embedding failed ({type(exc).__name__}).') from exc
    dimension = getattr(encoder, 'dimension', None)
    if (
        isinstance(dimension, bool)
        or not isinstance(dimension, int)
        or vectors.shape != (len(passages) + 1, dimension)
        or not np.isfinite(vectors).all()
    ):
        raise CompressionUnavailable('Sentence encoder returned invalid passage vectors.')
    norms = np.linalg.norm(vectors, axis=1)
    if not np.isfinite(norms).all() or np.any(norms == 0):
        raise CompressionUnavailable('Sentence encoder returned a zero or nonfinite vector.')
    normalized = vectors / norms[:, None]
    cosine = np.clip(normalized[1:] @ normalized[0], -1.0, 1.0)
    semantic = (cosine + 1.0) / 2.0
    return 0.5 * lexical + 0.5 * semantic, normalized[1:]


__all__ = [
    'CompressionUnavailable', 'ContextBudgetExceeded', 'Passage', 'PromptVariant', 'bm25s_available',
    'compose_context_request', 'compress_context', 'full_context', 'head_context', 'split_paragraphs',
]
