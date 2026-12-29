import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from aether.retrieval.encoder import (
    EncoderUnavailable,
    FastEmbedSentenceEncoder,
    MODEL_DIMENSION,
    MODEL_MAX_SEQUENCE_LENGTH,
)


class _UncappedTokenizer:
    def encode(self, text):
        return SimpleNamespace(ids=[0] * int(text))


class _CappedModel:
    def token_count(self, text):
        # FastEmbed caps token_count at the model limit. The adapter must not
        # rely on this value to detect input that the model would truncate.
        return min(int(text), MODEL_MAX_SEQUENCE_LENGTH)

    def embed(self, texts, *, batch_size):
        return [np.ones(MODEL_DIMENSION, dtype=np.float32) for _ in texts]


class RetrievalEncoderTest(unittest.TestCase):
    def make_encoder(self):
        encoder = object.__new__(FastEmbedSentenceEncoder)
        encoder._tokenizer = _UncappedTokenizer()
        encoder._model = _CappedModel()
        return encoder

    def test_missing_model_reports_setup_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing-model'
            with self.assertRaises(EncoderUnavailable):
                FastEmbedSentenceEncoder(path)

    def test_accepts_exact_limit_and_rejects_input_that_backend_would_truncate(self):
        encoder = self.make_encoder()
        self.assertEqual(encoder.encode(str(MODEL_MAX_SEQUENCE_LENGTH)).shape, (1, MODEL_DIMENSION))
        with self.assertRaisesRegex(ValueError, 'exceeds the 256-token encoder limit'):
            encoder.encode(str(MODEL_MAX_SEQUENCE_LENGTH + 1))

    def test_empty_batch_has_pinned_dimension(self):
        self.assertEqual(self.make_encoder().encode([]).shape, (0, MODEL_DIMENSION))


if __name__ == '__main__':
    unittest.main()
