"""Evaluate pinned retrieval and NLI thresholds on Cedar development families."""
import json
import os
from pathlib import Path
import platform
import sys
from importlib.metadata import version

import numpy as np

from aether.cedar import RULES
from aether.retrieval.encoder import (
    MODEL_LICENSE as EMBEDDING_LICENSE,
    MODEL_NAME as EMBEDDING_MODEL,
    MODEL_REVISION as EMBEDDING_REVISION,
    FastEmbedSentenceEncoder,
)
from aether.verification import DEFAULT_EVALUATED_TOPICS, PairVerifier
from aether.verification_model import (
    MODEL_FILES as NLI_FILES,
    MODEL_LICENSE as NLI_LICENSE,
    MODEL_NAME as NLI_MODEL,
    MODEL_ONNX_SHA256,
    MODEL_REVISION as NLI_REVISION,
    ONNX_REPOSITORY,
    ONNX_REVISION,
    OnnxNliPredictor,
)


COSINE_THRESHOLD = 0.85
ENTAILMENT_THRESHOLD = 0.90
CONTRADICTION_CEILING = 0.05


def cosine(left: np.ndarray, right: np.ndarray) -> float:
    denominator = float(np.linalg.norm(left) * np.linalg.norm(right))
    return float(np.dot(left, right) / denominator)


def model_root() -> Path:
    configured = os.environ.get('AETHER_MODEL_ROOT')
    if configured:
        return Path(configured).expanduser()
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'


def main() -> None:
    root = model_root()
    encoder = FastEmbedSentenceEncoder(root / 'all-MiniLM-L6-v2')
    predictor = OnnxNliPredictor(root / 'nli-deberta-v3-xsmall')
    verifier = PairVerifier(
        predictor,
        cosine_threshold=COSINE_THRESHOLD,
        entailment_threshold=ENTAILMENT_THRESHOLD,
        contradiction_ceiling=CONTRADICTION_CEILING,
    )
    observations = []
    seen_families = set()
    for rule in RULES:
        if rule['split'] != 'development' or rule['family'] in seen_families:
            continue
        seen_families.add(rule['family'])
        direct = rule['questions']['direct']
        paraphrase = rule['questions']['paraphrase']
        vectors = encoder.encode([direct, paraphrase])
        similarity = cosine(vectors[0], vectors[1])
        forward = predictor.predict(direct, paraphrase)
        reverse = predictor.predict(paraphrase, direct)
        decision = verifier.verify(direct, paraphrase, cosine_similarity=similarity)
        near_miss = verifier.verify(direct, rule['questions']['near_miss'], cosine_similarity=0.999)
        exception = verifier.verify(direct, rule['questions']['exception'], cosine_similarity=0.999)
        observations.append({
            'rule_id': rule['id'],
            'family': rule['family'],
            'topic': rule['topic'],
            'cosine_similarity': similarity,
            'forward_nli': {
                'contradiction': forward.contradiction,
                'entailment': forward.entailment,
                'neutral': forward.neutral,
            },
            'reverse_nli': {
                'contradiction': reverse.contradiction,
                'entailment': reverse.entailment,
                'neutral': reverse.neutral,
            },
            'paraphrase_decision': decision.reason,
            'inflated_score_near_miss_decision': near_miss.reason,
            'inflated_score_exception_decision': exception.reason,
        })
    accepted = sum(item['paraphrase_decision'] == 'verified_equivalent' for item in observations)
    negative_refusals = sum(
        item['inflated_score_near_miss_decision'] != 'verified_equivalent'
        and item['inflated_score_exception_decision'] != 'verified_equivalent'
        for item in observations
    )
    print(json.dumps({
        'environment': {'platform': platform.platform(), 'python': sys.version.split()[0]},
        'split': 'Cedar development families only; one row per family; held-out families were not read.',
        'runtimes': {'fastembed': version('fastembed'), 'onnxruntime': version('onnxruntime'), 'tokenizers': version('tokenizers')},
        'embedding_model': {
            'name': EMBEDDING_MODEL,
            'revision': EMBEDDING_REVISION,
            'dimension': encoder.dimension,
            'license': EMBEDDING_LICENSE,
        },
        'nli_model': {
            'name': NLI_MODEL,
            'revision': NLI_REVISION,
            'onnx_repository': ONNX_REPOSITORY,
            'onnx_revision': ONNX_REVISION,
            'license': NLI_LICENSE,
            'onnx_file': 'onnx/model_int8.onnx',
            'onnx_bytes': NLI_FILES['onnx/model_int8.onnx'],
            'onnx_sha256': MODEL_ONNX_SHA256,
            'label_order': ['contradiction', 'entailment', 'neutral'],
        },
        'thresholds': {
            'cosine_minimum': COSINE_THRESHOLD,
            'bidirectional_entailment_minimum': ENTAILMENT_THRESHOLD,
            'contradiction_maximum': CONTRADICTION_CEILING,
            'allowed_topics': DEFAULT_EVALUATED_TOPICS,
            'selection_reason': 'Keep candidate nomination permissive at 0.85; require at least 0.90 entailment both ways and no more than 0.05 contradiction; enable only topics with development paraphrase support.',
        },
        'summary': {
            'unique_development_families': len(observations),
            'accepted_reviewed_paraphrases': accepted,
            'development_families_with_refused_inflated_near_miss_and_exception': negative_refusals,
        },
        'observations': observations,
        'limitation': 'Small synthetic development set. Results are not held-out quality or wrong-reuse estimates.',
    }, indent=2))


if __name__ == '__main__':
    main()
