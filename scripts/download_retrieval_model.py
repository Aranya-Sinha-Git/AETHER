"""Download and verify the pinned FastEmbed MiniLM files outside the checkout."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen

from aether.retrieval.encoder import (
    MODEL_DIMENSION,
    MODEL_FILE_SIZES,
    MODEL_LICENSE,
    MODEL_MANIFEST,
    MODEL_MAX_SEQUENCE_LENGTH,
    MODEL_NAME,
    MODEL_ONNX_SHA256,
    MODEL_REPOSITORY,
    MODEL_REVISION,
    MODEL_TOKENIZER,
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_directory(directory: Path) -> dict[str, str]:
    hashes = {}
    for filename, expected_size in MODEL_FILE_SIZES.items():
        path = directory / filename
        if path.is_symlink() or not path.is_file() or path.stat().st_size != expected_size:
            raise ValueError(f'Pinned model file is missing or has the wrong size: {filename}')
        hashes[filename] = sha256_file(path)
    if hashes['model.onnx'] != MODEL_ONNX_SHA256:
        raise ValueError('Pinned ONNX file failed its SHA-256 check.')
    return hashes


def download(destination: str | Path) -> Path:
    destination = Path(destination).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[1]
    try:
        destination.relative_to(repository_root)
    except ValueError:
        pass
    else:
        raise ValueError('Keep downloaded embedding weights outside the repository checkout.')
    if destination.exists():
        verify_directory(destination)
        manifest = json.loads((destination / MODEL_MANIFEST).read_text(encoding='utf-8'))
        if manifest.get('revision') != MODEL_REVISION:
            raise ValueError('Existing embedding manifest does not match the pinned revision.')
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f'.{destination.name}.', suffix='.partial', dir=destination.parent))
    try:
        hashes = {}
        for filename, expected_size in MODEL_FILE_SIZES.items():
            url = f'https://huggingface.co/{MODEL_REPOSITORY}/resolve/{MODEL_REVISION}/{filename}?download=true'
            request = Request(url, headers={'User-Agent': 'AETHER-retrieval-model-setup/0.1'})
            path = staging / filename
            digest = hashlib.sha256()
            size = 0
            with urlopen(request, timeout=60) as response, path.open('wb') as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            if size != expected_size:
                raise ValueError(f'Downloaded {filename} has an unexpected size ({size}).')
            hashes[filename] = digest.hexdigest()
        if hashes['model.onnx'] != MODEL_ONNX_SHA256:
            raise ValueError('Downloaded ONNX file failed its SHA-256 check.')
        manifest = {
            'model_name': MODEL_NAME,
            'repository': MODEL_REPOSITORY,
            'revision': MODEL_REVISION,
            'dimension': MODEL_DIMENSION,
            'max_sequence_length': MODEL_MAX_SEQUENCE_LENGTH,
            'tokenizer': MODEL_TOKENIZER,
            'license': MODEL_LICENSE,
            'file_sha256': hashes,
        }
        (staging / MODEL_MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        verify_directory(staging)
        os.replace(staging, destination)
        staging = None
        return destination
    finally:
        if staging is not None:
            shutil.rmtree(staging)


def main() -> None:
    default_root = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'
    destination = download(default_root / 'all-MiniLM-L6-v2')
    print(f'Model verified: {destination}')
    print(f'Repository revision: {MODEL_REPOSITORY}@{MODEL_REVISION}')
    print(f'Dimension: {MODEL_DIMENSION}; maximum tokens: {MODEL_MAX_SEQUENCE_LENGTH}')
    print(f'License: {MODEL_LICENSE}')


if __name__ == '__main__':
    main()
