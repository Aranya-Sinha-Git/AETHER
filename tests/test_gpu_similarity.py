import importlib.util
import subprocess
import sys
import unittest

import numpy as np


def cuda_available():
    if importlib.util.find_spec('torch') is None:
        return False
    import torch

    return torch.cuda.is_available()


class GpuSimilarityImportTests(unittest.TestCase):
    def test_import_does_not_load_torch(self):
        script = "import sys; import aether.retrieval.gpu_similarity; assert 'torch' not in sys.modules"
        completed = subprocess.run(
            [sys.executable, '-c', script],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)


@unittest.skipUnless(cuda_available(), 'install the optional CUDA PyTorch wheel on a CUDA host')
class GpuSimilarityTests(unittest.TestCase):
    def test_odd_dimension_similarity_matches_float64_oracle(self):
        import torch

        from aether.retrieval.gpu_similarity import cosine_similarity_matrix

        rng = np.random.default_rng(20261230)
        corpus = rng.normal(size=(1_000, 127)).astype(np.float32)
        queries = rng.normal(size=(3, 127)).astype(np.float32)
        corpus /= np.linalg.norm(corpus.astype(np.float64), axis=1)[:, None].astype(np.float32)
        queries /= np.linalg.norm(queries.astype(np.float64), axis=1)[:, None].astype(np.float32)

        actual = cosine_similarity_matrix(
            torch.as_tensor(queries, device='cuda'),
            torch.as_tensor(corpus, device='cuda'),
        ).cpu().numpy()
        corpus64 = corpus.astype(np.float64)
        corpus64 /= np.linalg.norm(corpus64, axis=1)[:, None]
        queries64 = queries.astype(np.float64)
        queries64 /= np.linalg.norm(queries64, axis=1)[:, None]
        expected = queries64 @ corpus64.T

        self.assertEqual(actual.shape, (3, 1_000))
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-4)

    def test_dimension_mismatch_is_rejected(self):
        import torch

        from aether.retrieval.gpu_similarity import cosine_similarity_matrix

        queries = torch.ones((1, 127), dtype=torch.float32, device='cuda')
        corpus = torch.ones((4, 128), dtype=torch.float32, device='cuda')
        with self.assertRaisesRegex(ValueError, 'dimensions'):
            cosine_similarity_matrix(queries, corpus)

    def test_cpu_tensors_are_rejected_as_a_gpu_measurement(self):
        import torch

        from aether.retrieval.gpu_similarity import cosine_similarity_matrix

        queries = torch.ones((1, 127), dtype=torch.float32)
        corpus = torch.ones((4, 127), dtype=torch.float32)
        with self.assertRaisesRegex(ValueError, 'CUDA'):
            cosine_similarity_matrix(queries, corpus)

    def test_non_fp32_inputs_are_rejected(self):
        import torch

        from aether.retrieval.gpu_similarity import cosine_similarity_matrix

        queries = torch.ones((1, 127), dtype=torch.float64, device='cuda')
        corpus = torch.ones((4, 127), dtype=torch.float32, device='cuda')
        with self.assertRaisesRegex(ValueError, 'FP32'):
            cosine_similarity_matrix(queries, corpus)


if __name__ == '__main__':
    unittest.main()
