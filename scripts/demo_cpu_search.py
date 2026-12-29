"""Run a real FastEmbed MiniLM query against a small partitioned Cedar set."""
import hashlib
import json
import os
from pathlib import Path

from aether.cedar import RULES
from aether.retrieval import EmbeddingRecord, cosine_top_k
from aether.retrieval.encoder import (
    MODEL_DIMENSION,
    MODEL_LICENSE,
    MODEL_MAX_SEQUENCE_LENGTH,
    MODEL_NAME,
    MODEL_REVISION,
    FastEmbedSentenceEncoder,
)


def source_revision(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def main() -> None:
    model_path = Path(os.environ.get('AETHER_RETRIEVAL_MODEL_PATH', '')) if os.environ.get('AETHER_RETRIEVAL_MODEL_PATH') else (
        Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models' / 'all-MiniLM-L6-v2'
    )
    encoder = FastEmbedSentenceEncoder(model_path, threads=4)
    student = next(rule for rule in RULES if rule['id'] == 'gpu_student')
    staff = next(rule for rule in RULES if rule['id'] == 'gpu_staff')
    storage = next(rule for rule in RULES if rule['id'] == 'storage_home')
    query = student['questions']['direct']
    candidates = [
        ('v1.gpu_student.paraphrase', student['questions']['paraphrase']),
        ('v1.gpu_staff.direct', staff['questions']['direct']),
        ('v1.storage_home.direct', storage['questions']['direct']),
    ]
    vectors = encoder.encode([query, *(text for _, text in candidates)])
    records = [
        EmbeddingRecord(
            stable_id=stable_id,
            partition='cedar-v1-public',
            source_revision=source_revision(text),
            model_revision=encoder.model_revision,
            vector=vectors[index + 1],
        )
        for index, (stable_id, text) in enumerate(candidates)
    ]
    valid_revisions = {record.stable_id: record.source_revision for record in records}
    hits = cosine_top_k(
        vectors[0],
        records,
        partition='cedar-v1-public',
        current_source_revisions=valid_revisions,
        model_revision=encoder.model_revision,
        k=5,
    )
    print(json.dumps({
        'model': MODEL_NAME,
        'model_revision': MODEL_REVISION,
        'dimension': MODEL_DIMENSION,
        'max_sequence_length': MODEL_MAX_SEQUENCE_LENGTH,
        'license': MODEL_LICENSE,
        'query': query,
        'candidates': [
            {'stable_id': hit.stable_id, 'cosine_similarity': hit.score}
            for hit in hits
        ],
        'warning': 'Cosine ranking nominates candidates; it does not establish answer equivalence.',
    }, indent=2))


if __name__ == '__main__':
    main()
