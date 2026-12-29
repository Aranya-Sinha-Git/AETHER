"""Run one real verified paraphrase and one protected-role near-miss."""
import json
import os
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient

from aether.cache import ExactCache
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider
from aether.retrieval.encoder import FastEmbedSentenceEncoder
from aether.verification import PairVerifier
from aether.verification_model import MODEL_LICENSE, ONNX_REPOSITORY, ONNX_REVISION, OnnxNliPredictor


COSINE_THRESHOLD = 0.85
ENTAILMENT_THRESHOLD = 0.90
CONTRADICTION_CEILING = 0.05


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
    provider = FixtureProvider()
    results = []
    with tempfile.TemporaryDirectory(prefix='aether-verified-demo-') as temporary:
        cache = ExactCache(Path(temporary) / 'cache.sqlite')
        app = create_app(
            provider,
            credentials={'demo': ('cedar-public', 'demo', False)},
            cache=cache,
            semantic_encoder=encoder,
            semantic_verifier=verifier,
        )
        headers = {'Authorization': 'Bearer demo', 'X-Aether-Mode': 'verified'}
        with TestClient(app) as client:
            questions = [
                ('positive-original', 'What is the interactive login idle limit for users?'),
                ('positive-paraphrase', 'For users, what limit applies to interactive login idle limit?'),
                ('role-original', 'What is the GPU reservation for staff?'),
                ('role-near-miss', 'What is the GPU reservation for students?'),
            ]
            for label, question in questions:
                response = client.post(
                    '/v1/chat/completions',
                    json={'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': question}]},
                    headers=headers,
                )
                payload = response.json()
                results.append({
                    'case': label,
                    'http_status': response.status_code,
                    'cache': response.headers.get('x-aether-cache'),
                    'reason': response.headers.get('x-aether-reason'),
                    'answer': payload.get('choices', [{}])[0].get('message', {}).get('content'),
                    'upstream_prompt_tokens': payload.get('aether', {}).get('upstream_usage', {}).get('prompt_tokens'),
                })
    print(json.dumps({
        'thresholds': {
            'cosine_minimum': COSINE_THRESHOLD,
            'bidirectional_entailment_minimum': ENTAILMENT_THRESHOLD,
            'contradiction_maximum': CONTRADICTION_CEILING,
            'enabled_topics': verifier.allowed_topics,
        },
        'embedding_model_revision': encoder.model_revision,
        'nli_model_revision': predictor.model_revision,
        'nli_model_license': MODEL_LICENSE,
        'nli_onnx_artifact': f'{ONNX_REPOSITORY}@{ONNX_REVISION}',
        'requests': results,
        'provider_calls': provider.calls,
        'warning': 'One fixture demonstration; not a quality or performance benchmark.',
    }, indent=2))


if __name__ == '__main__':
    main()
