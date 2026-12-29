"""Conservative protected-fact and bidirectional NLI verification."""
from dataclasses import dataclass
import math
import re
from typing import Protocol

from aether.cedar import RULES


class VerifierUnavailable(RuntimeError):
    """The local NLI verifier is missing, corrupt or failed to run."""


class NliPredictor(Protocol):
    def predict(self, premise: str, hypothesis: str) -> 'NliScores': ...


@dataclass(frozen=True)
class NliScores:
    contradiction: float
    entailment: float
    neutral: float

    def __post_init__(self):
        values = (self.contradiction, self.entailment, self.neutral)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1 for value in values):
            raise ValueError('NLI scores must be finite probabilities')
        if abs(sum(values) - 1) > 1e-3:
            raise ValueError('NLI scores must sum to one')


@dataclass(frozen=True)
class VerificationDecision:
    accepted: bool
    reason: str
    forward: NliScores | None = None
    reverse: NliScores | None = None


@dataclass(frozen=True)
class ProtectedFacts:
    topics: tuple[str, ...]
    roles: tuple[str, ...]
    quantities: tuple[str, ...]
    names: tuple[str, ...]
    quoted_identifiers: tuple[str, ...]
    negation: tuple[str, ...]
    comparison_direction: tuple[str, ...]


_TOPICS = tuple(sorted({rule['topic'] for rule in RULES}, key=len, reverse=True))
_ROLES = tuple(sorted({rule[key] for rule in RULES for key in ('subject', 'exception_subject')}, key=len, reverse=True))
DEFAULT_EVALUATED_TOPICS = (
    'interactive login idle limit',
    'queued job limit',
    'running job limit',
    'external upload limit',
)
_QUESTION_WORDS = {'what', 'which', 'who', 'where', 'when', 'why', 'how', 'is', 'are', 'does', 'do', 'can', 'could', 'would', 'will', 'for'}
_NEGATION_WORDS = {'not', 'no', 'never', 'without', 'except', 'unless', 'neither', 'nor'}
_DIRECTIONS = (
    'no less than', 'no more than', 'not less than', 'not more than', 'at least', 'at most',
    'more than', 'less than', 'greater than', 'fewer than', 'higher than', 'lower than',
    'earlier than', 'later than', 'before', 'after', 'under', 'over', 'above', 'below',
    'exceeds', 'up to', 'within', 'between', 'equal to',
)
_QUANTITY = re.compile(
    r'(?<!\w)(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|'
    r'[$€£]\s*\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s*(?:USD|EUR|GBP|CAD|AUD|JPY)|'
    r'\d+(?:[.,]\d+)?(?:\s*(?:hours?|days?|minutes?|seconds?|weeks?|months?|years?|GB|TB|MB|jobs?|people|persons?))?)(?!\w)',
    re.IGNORECASE,
)
_QUOTED = re.compile(r'"([^"\n]+)"|“([^”\n]+)”|`([^`\n]+)`')
_NAME = re.compile(r'\b[A-Z][A-Za-z0-9_-]*\b')


def _known_phrases(text: str, phrases: tuple[str, ...]) -> tuple[str, ...]:
    lowered = text.casefold()
    found = []
    occupied = []
    for phrase in phrases:
        pattern = re.compile(r'(?<!\w)' + re.escape(phrase.casefold()) + r'(?!\w)')
        for match in pattern.finditer(lowered):
            if not any(match.start() < end and start < match.end() for start, end in occupied):
                found.append(phrase.casefold())
                occupied.append((match.start(), match.end()))
    return tuple(sorted(set(found)))


def protected_facts(text: str) -> ProtectedFacts | None:
    """Extract Cedar topic, role and lexical fact guards; None means abstain."""
    if not isinstance(text, str) or not text.strip():
        return None
    topics = _known_phrases(text, _TOPICS)
    if not topics:
        return None
    roles = _known_phrases(text, _ROLES)
    quantities = tuple(sorted(match.group(0).casefold().replace(' ', '') for match in _QUANTITY.finditer(text)))
    quoted = tuple(sorted(next(value for value in match.groups() if value is not None).strip() for match in _QUOTED.finditer(text)))
    names = tuple(sorted({name.casefold() for name in _NAME.findall(text) if name.casefold() not in _QUESTION_WORDS}))
    words = set(re.findall(r"[a-z]+", text.casefold()))
    negation = tuple(sorted(words & _NEGATION_WORDS))
    lowered = text.casefold()
    directions = tuple(sorted(direction for direction in _DIRECTIONS if re.search(r'(?<!\w)' + re.escape(direction) + r'(?!\w)', lowered)))
    return ProtectedFacts(topics, roles, quantities, names, quoted, negation, directions)


class PairVerifier:
    """Refuse protected-fact mismatches and require two-way NLI support."""

    def __init__(
        self,
        predictor: NliPredictor | None,
        *,
        cosine_threshold: float,
        entailment_threshold: float,
        contradiction_ceiling: float,
        allowed_topics: tuple[str, ...] = DEFAULT_EVALUATED_TOPICS,
    ) -> None:
        limits = (cosine_threshold, entailment_threshold, contradiction_ceiling)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1 for value in limits):
            raise ValueError('verification thresholds must be finite values from zero through one')
        self.predictor = predictor
        self.cosine_threshold = float(cosine_threshold)
        self.entailment_threshold = float(entailment_threshold)
        self.contradiction_ceiling = float(contradiction_ceiling)
        if not isinstance(allowed_topics, (tuple, list)) or not allowed_topics:
            raise ValueError('allowed_topics must name at least one evaluated Cedar topic')
        normalized_topics = tuple(sorted({topic.casefold() for topic in allowed_topics if isinstance(topic, str)}))
        if len(normalized_topics) != len(allowed_topics) or not set(normalized_topics).issubset({topic.casefold() for topic in _TOPICS}):
            raise ValueError('allowed_topics must be unique known Cedar topics')
        self.allowed_topics = normalized_topics

    def verify(self, stored_question: str, question: str, *, cosine_similarity: float) -> VerificationDecision:
        if isinstance(cosine_similarity, bool) or not isinstance(cosine_similarity, (int, float)) or not math.isfinite(cosine_similarity) or not -1 <= cosine_similarity <= 1:
            return VerificationDecision(False, 'invalid_similarity')
        if cosine_similarity < self.cosine_threshold:
            return VerificationDecision(False, 'similarity_below_threshold')
        stored_facts = protected_facts(stored_question)
        query_facts = protected_facts(question)
        if stored_facts is None or query_facts is None:
            return VerificationDecision(False, 'protected_fact_uncertain')
        if stored_facts != query_facts:
            return VerificationDecision(False, 'protected_fact_mismatch')
        if not set(stored_facts.topics).issubset(self.allowed_topics):
            return VerificationDecision(False, 'category_not_evaluated')
        if self.predictor is None:
            return VerificationDecision(False, 'verifier_unavailable')
        try:
            forward = self.predictor.predict(stored_question, question)
            reverse = self.predictor.predict(question, stored_question)
            if not isinstance(forward, NliScores) or not isinstance(reverse, NliScores):
                raise VerifierUnavailable('NLI predictor returned an invalid result')
        except (OSError, RuntimeError, TimeoutError, ValueError, VerifierUnavailable):
            return VerificationDecision(False, 'verifier_unavailable')
        if max(forward.contradiction, reverse.contradiction) > self.contradiction_ceiling:
            return VerificationDecision(False, 'nli_contradiction', forward, reverse)
        if min(forward.entailment, reverse.entailment) < self.entailment_threshold:
            return VerificationDecision(False, 'nli_ambiguous', forward, reverse)
        return VerificationDecision(True, 'verified_equivalent', forward, reverse)
