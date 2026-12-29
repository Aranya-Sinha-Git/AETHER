"""Small synthetic fixture call-count demonstration; no real inference."""
import asyncio
import hashlib
import json
import platform
import subprocess
import tempfile
import time
from pathlib import Path

import httpx
from aether.cache import ExactCache
from aether.gateway import create_app
from aether.providers.fixture import FixtureProvider


async def sample(mode):
    with tempfile.TemporaryDirectory() as directory:
        provider = FixtureProvider(delay=.1)
        app = create_app(provider, api_key='demo-only', cache=ExactCache(Path(directory) / 'demo.sqlite'), capacity=25)
        body = {'model': 'cedar-fixture', 'messages': [{'role': 'user', 'content': 'What is the GPU reservation for students?'}]}
        headers = {'Authorization': 'Bearer demo-only', 'X-Aether-Mode': mode}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
            start = time.perf_counter()
            results = await asyncio.gather(*(client.post('/v1/chat/completions', json=body, headers=headers) for _ in range(20)))
            seconds = time.perf_counter() - start
            calls = provider.calls
            followup = await client.post('/v1/chat/completions', json=body, headers=headers)
            return {'mode': mode, 'requests': len(results), 'provider_calls': calls,
                    'statuses': [r.status_code for r in results], 'cache_paths': [r.headers.get('x-aether-cache') for r in results],
                    'burst_seconds': seconds, 'followup_cache': followup.headers.get('x-aether-cache'),
                    'followup_answer': followup.json()['choices'][0]['message']['content'],
                    'pending_after': len(app.state.coalescer.pending)}


async def main():
    # Warm up both paths separately; each sample uses a new database and provider.
    for mode in ('off', 'exact'):
        await sample(mode)
    observations = []
    for _ in range(3):
        for mode in ('off', 'exact'):
            observations.append(await sample(mode))
    root = Path(__file__).resolve().parent.parent
    files = ('src/aether/gateway.py', 'src/aether/cache.py', 'src/aether/coalescing.py',
             'src/aether/cedar.py', 'src/aether/providers/fixture.py', 'scripts/demo_exact.py')
    hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files}
    baseline = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
    print(json.dumps({'fixture_only': True, 'note': 'Synthetic outputs; no inference performance or answer-quality claim.',
                      'python': platform.python_version(), 'platform': platform.platform(),
                      'fixture_delay_seconds': .1, 'warmups_per_mode': 1, 'repeats_per_mode': 3,
                      'concurrency': 20, 'baseline_commit': baseline, 'source_files_sha256': hashes, 'observations': observations}, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
