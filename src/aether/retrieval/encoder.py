"""Optional pinned FastEmbed adapter for the CPU MiniLM sentence encoder."""
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np


MODEL_NAME = 'sentence-transformers/all-MiniLM-L6-v2'
MODEL_REPOSITORY = 'Qdrant/all-MiniLM-L6-v2-onnx'
MODEL_REVISION = 'd13954661f83248295ba75c1ed411eef3b7b936e'
MODEL_DIMENSION = 384
MODEL_MAX_SEQUENCE_LENGTH = 256
MODEL_TOKENIZER = 'BERT WordPiece tokenizer.json'
MODEL_LICENSE = 'Apache-2.0'
MODEL_FILE_SIZES = {
    'config.json': 650,
    'model.onnx': 90387630,
    'special_tokens_map.json': 695,
    'tokenizer.json': 711649,
    'tokenizer_config.json': 1412,
    'vocab.txt': 231508,
}
MODEL_ONNX_SHA256 = 'bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5'
MODEL_MANIFEST = 'aether-model-manifest.json'


class EncoderUnavailable(RuntimeError):
    """The pinned local embedding model or runtime is unavailable."""


class FastEmbedSentenceEncoder:
    """Encode text using the pinned ONNX model without permitting downloads."""

    model_name = MODEL_NAME
    model_revision = MODEL_REVISION
    dimension = MODEL_DIMENSION
    max_sequence_length = MODEL_MAX_SEQUENCE_LENGTH
    tokenizer = MODEL_TOKENIZER
    license = MODEL_LICENSE

    def __init__(
        self,
        model_path: str | Path,
        *,
        threads: int = 4,
        fastembed_factory: Callable[..., Any] | None = None,
    ) -> None:
        if isinstance(threads, bool) or not isinstance(threads, int) or threads < 1:
            raise ValueError('threads must be a positive integer')
        self.model_path = Path(model_path).expanduser()
        self._verify_model_files()
        if fastembed_factory is None:
            try:
                from fastembed import TextEmbedding
                from tokenizers import Tokenizer
            except (ImportError, OSError) as exc:
                raise EncoderUnavailable(
                    'FastEmbed is unavailable; install the optional retrieval extra '
                    '(see docs/DEVELOPMENT.md).'
                ) from exc
            fastembed_factory = TextEmbedding
        else:
            try:
                from tokenizers import Tokenizer
            except (ImportError, OSError) as exc:
                raise EncoderUnavailable(
                    'The pinned tokenizer runtime is unavailable; install the optional retrieval extra.'
                ) from exc
        try:
            # tokenizer.json carries a 256-token truncation setting. Disable it
            # here so the adapter can reject an overlong input before inference.
            self._tokenizer = Tokenizer.from_file(str(self.model_path / 'tokenizer.json'))
            self._tokenizer.no_truncation()
        except (OSError, RuntimeError, ValueError) as exc:
            raise EncoderUnavailable('Could not load the pinned local tokenizer.') from exc
        try:
            self._model = fastembed_factory(
                model_name=MODEL_NAME,
                specific_model_path=str(self.model_path),
                local_files_only=True,
                cuda=False,
                threads=threads,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            raise EncoderUnavailable(
                f'Could not load the pinned local sentence encoder ({type(exc).__name__}).'
            ) from exc

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
        return digest.hexdigest()

    def _verify_model_files(self) -> None:
        manifest_path = self.model_path / MODEL_MANIFEST
        if not self.model_path.is_dir() or not manifest_path.is_file():
            raise EncoderUnavailable(
                f'Pinned embedding files are missing from {self.model_path}. '
                'Run scripts/download_retrieval_model.py first.'
            )
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise EncoderUnavailable('The local embedding manifest is unreadable.') from exc
        if not isinstance(manifest, dict):
            raise EncoderUnavailable('The local embedding manifest must be a JSON object.')
        expected = {
            'model_name': MODEL_NAME,
            'repository': MODEL_REPOSITORY,
            'revision': MODEL_REVISION,
            'dimension': MODEL_DIMENSION,
            'max_sequence_length': MODEL_MAX_SEQUENCE_LENGTH,
            'tokenizer': MODEL_TOKENIZER,
            'license': MODEL_LICENSE,
        }
        if any(manifest.get(key) != value for key, value in expected.items()):
            raise EncoderUnavailable('The local embedding manifest does not match the pinned model.')
        expected_hashes = manifest.get('file_sha256')
        if not isinstance(expected_hashes, dict) or set(expected_hashes) != set(MODEL_FILE_SIZES):
            raise EncoderUnavailable('The local embedding manifest has an invalid file list.')
        for filename, size in MODEL_FILE_SIZES.items():
            path = self.model_path / filename
            if not path.is_file() or path.stat().st_size != size:
                raise EncoderUnavailable(f'Pinned embedding file has an unexpected size: {filename}.')
            observed_hash = self._sha256(path)
            if observed_hash != expected_hashes[filename]:
                raise EncoderUnavailable(f'Pinned embedding file failed its SHA-256 check: {filename}.')
        if expected_hashes['model.onnx'] != MODEL_ONNX_SHA256:
            raise EncoderUnavailable('The ONNX model hash does not match the pinned revision.')

    def encode(self, texts: Iterable[str], *, batch_size: int = 16) -> np.ndarray:
        """Return one finite model vector per text; reject encoder truncation."""
        if isinstance(texts, str):
            values = [texts]
        else:
            values = list(texts)
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError('batch_size must be a positive integer')
        if any(not isinstance(text, str) or not text.strip() for text in values):
            raise ValueError('texts must be nonempty strings')
        if not values:
            return np.empty((0, MODEL_DIMENSION), dtype=np.float32)
        try:
            for index, text in enumerate(values):
                if len(self._tokenizer.encode(text).ids) > MODEL_MAX_SEQUENCE_LENGTH:
                    raise ValueError(f'text at index {index} exceeds the 256-token encoder limit')
            vectors = np.asarray(list(self._model.embed(values, batch_size=batch_size)), dtype=np.float32)
        except ValueError:
            raise
        except (OSError, RuntimeError) as exc:
            raise EncoderUnavailable(f'Local embedding failed ({type(exc).__name__}).') from exc
        if vectors.shape != (len(values), MODEL_DIMENSION):
            raise EncoderUnavailable('Local encoder returned an unexpected vector shape.')
        if not np.isfinite(vectors).all() or np.any(np.linalg.norm(vectors, axis=1) == 0):
            raise EncoderUnavailable('Local encoder returned a nonfinite or zero vector.')
        return vectors
