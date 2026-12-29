"""Pinned local ONNX natural-language-inference model adapter."""
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from aether.verification import NliScores, VerifierUnavailable


MODEL_NAME = 'cross-encoder/nli-deberta-v3-xsmall'
MODEL_REVISION = 'a150876415327c80daeff35ca6f68f5ed8cf5c24'
ONNX_REPOSITORY = 'onnx-community/nli-deberta-v3-xsmall-ONNX'
ONNX_REVISION = 'e8b96a58cbfed9e8d43932208db32a2a74a98e51'
MODEL_LICENSE = 'Apache-2.0'
MODEL_MAX_SEQUENCE_LENGTH = 512
MODEL_FILES = {
    'config.json': 1119,
    'onnx/model_int8.onnx': 90681655,
    'special_tokens_map.json': 970,
    'tokenizer.json': 8648864,
    'tokenizer_config.json': 1287,
}
MODEL_ONNX_SHA256 = '917be49acaa1b850ff0328437f0b29fdf901381295ec098962224ab50807593e'
MODEL_MANIFEST = 'aether-nli-manifest.json'
LABEL_INDEX = {'contradiction': 0, 'entailment': 1, 'neutral': 2}


class OnnxNliPredictor:
    """Score one premise/hypothesis pair using CPU ONNX Runtime only."""

    model_name = MODEL_NAME
    model_revision = MODEL_REVISION
    onnx_repository = ONNX_REPOSITORY
    onnx_revision = ONNX_REVISION
    license = MODEL_LICENSE
    max_sequence_length = MODEL_MAX_SEQUENCE_LENGTH

    def __init__(self, model_path: str | Path, *, threads: int = 2):
        if isinstance(threads, bool) or not isinstance(threads, int) or threads < 1:
            raise ValueError('threads must be a positive integer')
        self.model_path = Path(model_path).expanduser()
        self._verify_files()
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except (ImportError, OSError) as exc:
            raise VerifierUnavailable(
                'ONNX Runtime and tokenizers are unavailable; install the optional verification extra.'
            ) from exc
        try:
            options = ort.SessionOptions()
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = 1
            options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            self._session = ort.InferenceSession(
                str(self.model_path / 'onnx' / 'model_int8.onnx'),
                sess_options=options,
                providers=['CPUExecutionProvider'],
            )
            self._tokenizer = Tokenizer.from_file(str(self.model_path / 'tokenizer.json'))
            self._tokenizer.no_truncation()
        except Exception as exc:
            raise VerifierUnavailable(f'Could not load the pinned local NLI model ({type(exc).__name__}).') from exc
        self._inputs = {item.name: item for item in self._session.get_inputs()}
        if 'input_ids' not in self._inputs or 'attention_mask' not in self._inputs:
            raise VerifierUnavailable('The pinned NLI ONNX model has unsupported inputs.')
        if any(name not in {'input_ids', 'attention_mask', 'token_type_ids', 'position_ids'} for name in self._inputs):
            raise VerifierUnavailable('The pinned NLI ONNX model has an unknown required input.')
        self._output_names = [output.name for output in self._session.get_outputs()]
        if not self._output_names:
            raise VerifierUnavailable('The pinned NLI ONNX model has no outputs.')

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open('rb') as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                digest.update(chunk)
        return digest.hexdigest()

    def _verify_files(self) -> None:
        manifest_path = self.model_path / MODEL_MANIFEST
        if not self.model_path.is_dir() or not manifest_path.is_file():
            raise VerifierUnavailable(
                f'Pinned NLI files are missing from {self.model_path}. '
                'Run scripts/download_verification_model.py first.'
            )
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise VerifierUnavailable('The local NLI manifest is unreadable.') from exc
        if not isinstance(manifest, dict) or any(manifest.get(key) != value for key, value in {
            'model_name': MODEL_NAME,
            'model_revision': MODEL_REVISION,
            'onnx_repository': ONNX_REPOSITORY,
            'onnx_revision': ONNX_REVISION,
            'license': MODEL_LICENSE,
            'max_sequence_length': MODEL_MAX_SEQUENCE_LENGTH,
            'labels': LABEL_INDEX,
        }.items()):
            raise VerifierUnavailable('The local NLI manifest does not match the pinned model.')
        hashes = manifest.get('file_sha256')
        if not isinstance(hashes, dict) or set(hashes) != set(MODEL_FILES):
            raise VerifierUnavailable('The local NLI manifest has an invalid file list.')
        for filename, expected_size in MODEL_FILES.items():
            path = self.model_path / filename
            if path.is_symlink() or not path.is_file() or path.stat().st_size != expected_size:
                raise VerifierUnavailable(f'Pinned NLI file has an unexpected size: {filename}.')
            if self._sha256(path) != hashes[filename]:
                raise VerifierUnavailable(f'Pinned NLI file failed its SHA-256 check: {filename}.')
        if hashes['onnx/model_int8.onnx'] != MODEL_ONNX_SHA256:
            raise VerifierUnavailable('The NLI ONNX hash does not match the pinned model revision.')

    def predict(self, premise: str, hypothesis: str) -> NliScores:
        if not isinstance(premise, str) or not premise.strip() or not isinstance(hypothesis, str) or not hypothesis.strip():
            raise ValueError('premise and hypothesis must be nonempty strings')
        try:
            encoding = self._tokenizer.encode(premise, hypothesis)
            if len(encoding.ids) > MODEL_MAX_SEQUENCE_LENGTH:
                raise ValueError('NLI premise and hypothesis exceed the 512-token model limit')
            values = {
                'input_ids': encoding.ids,
                'attention_mask': encoding.attention_mask,
                'token_type_ids': encoding.type_ids,
                'position_ids': list(range(len(encoding.ids))),
            }
            feed = {}
            for name, spec in self._inputs.items():
                if spec.type == 'tensor(int32)':
                    dtype = np.int32
                elif spec.type == 'tensor(int64)':
                    dtype = np.int64
                else:
                    raise VerifierUnavailable(f'Unsupported NLI input type: {spec.type}.')
                feed[name] = np.asarray([values[name]], dtype=dtype)
            output = np.asarray(self._session.run(self._output_names, feed)[0], dtype=np.float64).reshape(-1)
        except (ValueError, VerifierUnavailable):
            raise
        except Exception as exc:
            raise VerifierUnavailable(f'Local NLI inference failed ({type(exc).__name__}).') from exc
        if output.shape != (3,) or not np.isfinite(output).all():
            raise VerifierUnavailable('The pinned NLI model returned invalid scores.')
        shifted = output - np.max(output)
        probabilities = np.exp(shifted)
        probabilities /= math.fsum(float(value) for value in probabilities)
        return NliScores(
            contradiction=float(probabilities[LABEL_INDEX['contradiction']]),
            entailment=float(probabilities[LABEL_INDEX['entailment']]),
            neutral=float(probabilities[LABEL_INDEX['neutral']]),
        )
