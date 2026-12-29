"""Download and verify the pinned local NLI ONNX model outside the checkout."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen

from aether.verification_model import (
    LABEL_INDEX,
    MODEL_FILES,
    MODEL_LICENSE,
    MODEL_MANIFEST,
    MODEL_MAX_SEQUENCE_LENGTH,
    MODEL_NAME,
    MODEL_ONNX_SHA256,
    MODEL_REVISION,
    ONNX_REPOSITORY,
    ONNX_REVISION,
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def download(destination: str | Path) -> Path:
    destination = Path(destination).expanduser().resolve()
    repository_root = Path(__file__).resolve().parents[1]
    try:
        destination.relative_to(repository_root)
    except ValueError:
        pass
    else:
        raise ValueError('Keep NLI weights outside the repository checkout.')
    if destination.exists():
        manifest_path = destination / MODEL_MANIFEST
        try:
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            if not isinstance(manifest, dict) or manifest.get('onnx_revision') != ONNX_REVISION:
                raise ValueError('Existing NLI manifest does not match the pinned revision.')
            hashes = manifest['file_sha256']
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ValueError('Existing NLI model directory is incomplete or has a corrupt manifest.') from exc
        for filename, expected_size in MODEL_FILES.items():
            path = destination / filename
            if path.is_symlink() or not path.is_file() or path.stat().st_size != expected_size or sha256_file(path) != hashes.get(filename):
                raise ValueError(f'Existing NLI model file failed verification: {filename}.')
        if hashes.get('onnx/model_int8.onnx') != MODEL_ONNX_SHA256:
            raise ValueError('Existing NLI ONNX file does not match its pinned hash.')
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f'.{destination.name}.', suffix='.partial', dir=destination.parent))
    try:
        hashes = {}
        for filename, expected_size in MODEL_FILES.items():
            url = f'https://huggingface.co/{ONNX_REPOSITORY}/resolve/{ONNX_REVISION}/{filename}?download=true'
            request = Request(url, headers={'User-Agent': 'AETHER-verification-model-setup/0.1'})
            path = staging / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            size = 0
            with urlopen(request, timeout=60) as response, path.open('wb') as output:
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            if size != expected_size:
                raise ValueError(f'Downloaded NLI file has an unexpected size: {filename}.')
            hashes[filename] = digest.hexdigest()
        if hashes['onnx/model_int8.onnx'] != MODEL_ONNX_SHA256:
            raise ValueError('Downloaded NLI ONNX file failed its SHA-256 check.')
        manifest = {
            'model_name': MODEL_NAME,
            'model_revision': MODEL_REVISION,
            'onnx_repository': ONNX_REPOSITORY,
            'onnx_revision': ONNX_REVISION,
            'license': MODEL_LICENSE,
            'max_sequence_length': MODEL_MAX_SEQUENCE_LENGTH,
            'labels': LABEL_INDEX,
            'file_sha256': hashes,
        }
        (staging / MODEL_MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        os.replace(staging, destination)
        staging = None
        return destination
    finally:
        if staging is not None:
            shutil.rmtree(staging)


def main() -> None:
    default_root = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'
    destination = download(default_root / 'nli-deberta-v3-xsmall')
    print(f'NLI model verified: {destination}')
    print(f'Source: {MODEL_NAME}@{MODEL_REVISION} ({MODEL_LICENSE})')
    print(f'ONNX: {ONNX_REPOSITORY}@{ONNX_REVISION}; {MODEL_FILES["onnx/model_int8.onnx"]} bytes')
    print(f'Maximum pair tokens: {MODEL_MAX_SEQUENCE_LENGTH}')


if __name__ == '__main__':
    main()
