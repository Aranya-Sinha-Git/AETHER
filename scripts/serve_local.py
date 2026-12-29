"""Serve the configured local GGUF through AETHER's loopback chat endpoint."""
import os
from pathlib import Path

import uvicorn

from aether.gateway import create_app
from aether.providers.local import LocalLlamaProvider


def main():
    api_key = os.environ.get('AETHER_API_KEY')
    if not api_key:
        raise SystemExit('Set AETHER_API_KEY in the local environment before starting the service.')
    model_path = os.environ.get('AETHER_MODEL_PATH')
    if not model_path:
        model_path = str(Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether' / 'models' /
                         'qwen2.5-1.5b-instruct-q4_k_m.gguf')
    try:
        port = int(os.environ.get('AETHER_PORT', '8000'))
    except ValueError as exc:
        raise SystemExit('AETHER_PORT must be a valid TCP port.') from exc
    if not 1 <= port <= 65535:
        raise SystemExit('AETHER_PORT must be between 1 and 65535.')
    app = create_app(LocalLlamaProvider(model_path), api_key=api_key)
    uvicorn.run(app, host='127.0.0.1', port=port)


if __name__ == '__main__':
    main()
