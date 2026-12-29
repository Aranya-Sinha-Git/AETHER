"""Download and verify the pinned optional Qwen GGUF outside the checkout."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen


MODELS = {
    '0.5b': {
        'repository': 'Qwen/Qwen2.5-0.5B-Instruct-GGUF',
        'revision': '9217f5db79a29953eb74d5343926648285ec7e67',
        'filename': 'qwen2.5-0.5b-instruct-q4_k_m.gguf',
        'sha256': '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db',
        'size_bytes': 491400032,
    },
    '1.5b': {
        'repository': 'Qwen/Qwen2.5-1.5B-Instruct-GGUF',
        'revision': '91cad51170dc346986eccefdc2dd33a9da36ead9',
        'filename': 'qwen2.5-1.5b-instruct-q4_k_m.gguf',
        'sha256': '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e',
        'size_bytes': 1117320736,
    },
}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def download(destination, variant='1.5b'):
    if variant not in MODELS:
        raise ValueError(f'unknown model variant: {variant}')
    artifact = MODELS[variant]
    expected_hash = artifact['sha256']
    expected_size = artifact['size_bytes']
    destination = Path(destination).expanduser().resolve()
    if destination.exists():
        if destination.is_file() and destination.stat().st_size == expected_size and sha256_file(destination) == expected_hash:
            return destination
        raise FileExistsError(f'Existing model file does not match the pinned artifact: {destination}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://huggingface.co/{artifact['repository']}/resolve/{artifact['revision']}/{artifact['filename']}?download=true"
    request = Request(url, headers={'User-Agent': 'AETHER-local-model-setup/0.1'})
    temporary_path = None
    try:
        with urlopen(request, timeout=60) as response, tempfile.NamedTemporaryFile(
            mode='wb', dir=destination.parent, prefix=destination.name + '.', suffix='.part', delete=False
        ) as output:
            temporary_path = Path(output.name)
            digest = hashlib.sha256()
            size = 0
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        if size != expected_size or digest.hexdigest() != expected_hash:
            raise ValueError(f'Downloaded artifact failed pinned size or SHA-256 check ({size} bytes).')
        os.replace(temporary_path, destination)
        temporary_path = None
        return destination
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    default_root = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models'
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--variant', choices=sorted(MODELS), default='1.5b')
    parser.add_argument('destination', nargs='?', type=Path)
    args = parser.parse_args()
    artifact = MODELS[args.variant]
    destination = args.destination or default_root / artifact['filename']
    path = download(destination, args.variant)
    print(f'Model verified: {path}')
    print(f"Repository revision: {artifact['repository']}@{artifact['revision']}")
    print(f"SHA-256: {artifact['sha256']}")
    print('License: Apache-2.0 (see the pinned model repository LICENSE file).')


if __name__ == '__main__':
    main()
