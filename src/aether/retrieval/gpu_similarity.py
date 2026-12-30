"""Optional CUDA cosine-similarity primitive for pre-normalized FP32 rows."""


def cosine_similarity_matrix(query_rows, corpus_rows):
    """Return query-by-corpus cosine scores using CUDA FP32 matmul.

    Both inputs must be finite, L2-normalized FP32 torch tensors already on
    the same CUDA device. Keeping normalization and transfers with the caller
    lets a benchmark report those costs separately from resident matmul.
    """
    try:
        import torch
    except (ImportError, OSError) as exc:
        raise RuntimeError('Install a compatible prebuilt CUDA PyTorch wheel for this experiment.') from exc

    if not isinstance(query_rows, torch.Tensor) or not isinstance(corpus_rows, torch.Tensor):
        raise TypeError('query and corpus rows must be torch tensors')
    if query_rows.ndim != 2 or corpus_rows.ndim != 2:
        raise ValueError('query and corpus rows must be two-dimensional matrices')
    if query_rows.shape[0] < 1 or corpus_rows.shape[0] < 1 or query_rows.shape[1] < 1:
        raise ValueError('query and corpus matrices must be nonempty')
    if query_rows.shape[1] != corpus_rows.shape[1]:
        raise ValueError('query and corpus dimensions must match')
    if query_rows.dtype != torch.float32 or corpus_rows.dtype != torch.float32:
        raise ValueError('query and corpus rows must use FP32')
    if query_rows.device.type != 'cuda' or corpus_rows.device.type != 'cuda':
        raise ValueError('query and corpus tensors must be on CUDA')
    if query_rows.device != corpus_rows.device:
        raise ValueError('query and corpus tensors must use the same CUDA device')
    return torch.mm(query_rows, corpus_rows.T)
