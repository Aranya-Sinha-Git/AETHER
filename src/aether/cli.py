"""Installed CPU-first commands for the AETHER application."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import tempfile


def _user_data_dir() -> Path:
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Aether'


def serve() -> None:
    """Start the model gateway on loopback."""
    parser = argparse.ArgumentParser(description=__doc__)
    model_default = (
        Path(os.environ['AETHER_MODEL_PATH'])
        if os.environ.get('AETHER_MODEL_PATH')
        else _user_data_dir() / 'models' / 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
    )
    parser.add_argument('--model', type=Path, default=model_default)
    parser.add_argument('--provider', choices=('local', 'openai', 'anthropic', 'gemini'), default=os.environ.get('AETHER_PROVIDER', 'local'))
    parser.add_argument('--provider-model', default=os.environ.get('AETHER_PROVIDER_MODEL'))
    parser.add_argument('--port', type=int, default=None)
    parser.add_argument('--cache', type=Path, default=None)
    args = parser.parse_args()

    api_key = os.environ.get('AETHER_API_KEY')
    if not api_key:
        parser.error('Set AETHER_API_KEY in the local environment; the key is never accepted as a command-line argument.')
    port_text = str(args.port) if args.port is not None else os.environ.get('AETHER_PORT', '8000')
    try:
        port = int(port_text)
    except ValueError:
        parser.error('AETHER_PORT must be a valid TCP port.')
    if not 1 <= port <= 65535:
        parser.error('AETHER_PORT must be between 1 and 65535.')
    try:
        ttl = int(os.environ.get('AETHER_CACHE_TTL_SECONDS', '900'))
    except ValueError:
        parser.error('AETHER_CACHE_TTL_SECONDS must be a positive integer.')
    if ttl <= 0:
        parser.error('AETHER_CACHE_TTL_SECONDS must be a positive integer.')

    cache_path = args.cache or Path(os.environ.get('AETHER_CACHE_PATH', _user_data_dir() / 'cache.sqlite3'))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import uvicorn
        from aether.cache import ExactCache
        from aether.gateway import create_app
        from aether.providers.local import LocalLlamaProvider
    except ImportError as exc:
        parser.error(f'Gateway or model runtime is missing ({exc.name}); install the gateway and models extras first.')

    cache = ExactCache(cache_path, ttl=ttl)
    if args.provider == 'local':
        provider = LocalLlamaProvider(args.model, n_ctx=2048, n_gpu_layers=0)
    else:
        from aether.providers.hosted import HostedProvider
        key_name = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[args.provider]
        if not os.environ.get(key_name) or not args.provider_model:
            parser.error(f'Set {key_name} and AETHER_PROVIDER_MODEL (or --provider-model).')
        try:
            provider = HostedProvider(args.provider, args.provider_model, os.environ[key_name])
        except ValueError as exc:
            parser.error(str(exc))
    app = create_app(
        provider,
        credentials={api_key: ('local', 'local', True)},
        cache=cache,
        timeout=60.0 if args.provider != 'local' else 10.0,
    )
    uvicorn.run(app, host='127.0.0.1', port=port)


async def _fixture_demo() -> dict:
    import httpx
    from aether.cache import ExactCache
    from aether.gateway import create_app
    from aether.providers.fixture import FixtureProvider

    with tempfile.TemporaryDirectory(prefix='aether-demo-') as temporary:
        provider = FixtureProvider()
        app = create_app(
            provider,
            credentials={'demo-only': ('local', 'demo', True)},
            cache=ExactCache(Path(temporary) / 'cache.sqlite3'),
        )
        headers = {'Authorization': 'Bearer demo-only'}
        body = {
            'model': 'cedar-fixture',
            'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}],
        }
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=('127.0.0.1', 12345)),
            base_url='http://aether.local',
        ) as client:
            health = await client.get('/health')
            readiness = await client.get('/ready')
            first = await client.post('/v1/chat/completions', json=body, headers={**headers, 'X-Aether-Mode': 'exact'})
            repeated = await client.post('/v1/chat/completions', json=body, headers={**headers, 'X-Aether-Mode': 'exact'})
            cleared = await client.delete('/admin/cache', headers=headers)
            after_clear = await client.post('/v1/chat/completions', json=body, headers={**headers, 'X-Aether-Mode': 'exact'})

        checks = {
            'health': health.status_code == 200,
            'readiness': readiness.status_code == 200 and readiness.json().get('provider') == 'ready',
            'first_request_missed': first.status_code == 200 and first.headers.get('x-aether-cache') == 'miss',
            'repeat_hit': repeated.status_code == 200 and repeated.headers.get('x-aether-cache') == 'exact',
            'clear_succeeded': cleared.status_code == 200 and cleared.json().get('affected') == 1,
            'clear_forced_fresh_request': after_clear.status_code == 200 and after_clear.headers.get('x-aether-cache') == 'miss',
            'provider_call_count': provider.calls == 2,
        }
        if not all(checks.values()):
            raise RuntimeError(f'Fixture walkthrough failed: {checks}')
        return {
            'fixture_only': True,
            'network_or_model_used': False,
            'checks': checks,
            'health_status': health.status_code,
            'readiness_status': readiness.status_code,
            'readiness': readiness.json(),
            'first_exact_request': {'status': first.status_code, 'cache': first.headers.get('x-aether-cache')},
            'identical_request': {'status': repeated.status_code, 'cache': repeated.headers.get('x-aether-cache')},
            'clear': {'status': cleared.status_code, 'affected': cleared.json().get('affected')},
            'after_clear_request': {'status': after_clear.status_code, 'cache': after_clear.headers.get('x-aether-cache')},
            'provider_calls': provider.calls,
            'answer': after_clear.json()['choices'][0]['message']['content'],
        }


def demo() -> None:
    """Run a no-model, in-process gateway and exact-cache walkthrough."""
    try:
        result = asyncio.run(_fixture_demo())
    except ImportError as exc:
        raise SystemExit(f'Missing demo dependency {exc.name}; install the demo extra.') from exc
    print(json.dumps(result, indent=2, ensure_ascii=False))
