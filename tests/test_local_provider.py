import asyncio
from pathlib import Path
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

from fastapi.testclient import TestClient

from aether.providers import CompletionRequest
from aether.providers.local import (
    LocalLlamaProvider,
    MODEL_ID,
    PINNED_MODEL_SHA256,
    PINNED_RUNTIME_VERSION,
    _cache_identity_for,
)
from aether.gateway import create_app


class FakeLlama:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.last_call = None
        self.calls = []

    def create_chat_completion(self, **kwargs):
        self.last_call = kwargs
        self.calls.append(kwargs)
        return {
            "choices": [{
                "message": {"role": "assistant", "content": "2 hours"},
                "finish_reason": "stop",
            }],
            "usage": {"prompt_tokens": 37, "completion_tokens": 2, "total_tokens": 39},
        }


class FakeChatFormatter:
    template = 'test-chat-template'
    add_generation_prompt = True

    def __call__(self, *, messages, **kwargs):
        system = messages[0]['content'] if messages[0]['role'] == 'system' else ''
        question = messages[-1]['content']
        rendered = f'<bos><system>{system}</system><user>{question}</user><assistant>'
        return SimpleNamespace(prompt=rendered, added_special=True)


class TokenCountingLlama(FakeLlama):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.chat_format = 'test-template'
        self.chat_handler = None
        self.formatter = FakeChatFormatter()
        self._chat_handlers = {'test-template': self._make_handler(self.formatter)}
        self.tokenize_calls = []

    @staticmethod
    def _make_handler(formatter):
        def handler(**kwargs):
            return formatter
        return handler

    def tokenize(self, text, *, add_bos, special):
        self.tokenize_calls.append((text, add_bos, special))
        return list(range(len(text.decode('utf-8').split())))


class LocalProviderTest(unittest.TestCase):
    def test_cache_identity_requires_pinned_artifact_runtime_and_cpu(self):
        arguments = {
            'model_sha256': PINNED_MODEL_SHA256,
            'n_ctx': 2048,
            'n_threads': 4,
            'n_gpu_layers': 0,
            'runtime_version': PINNED_RUNTIME_VERSION,
            'chat_template': '{% for message in messages %}{{ message.content }}{% endfor %}',
            'eos_token': '<eos>',
            'bos_token': '<bos>',
            'add_generation_prompt': True,
            'stop_token_ids': [2],
        }
        identity = _cache_identity_for(**arguments)
        self.assertEqual(identity['model_sha256'], PINNED_MODEL_SHA256)
        self.assertEqual(identity['threads'], 4)
        self.assertEqual(identity['gpu_layers'], 0)
        self.assertNotEqual(_cache_identity_for(**{**arguments, 'n_ctx': 4096}), identity)
        changed_template = _cache_identity_for(
            **{**arguments, 'chat_template': arguments['chat_template'] + ' '},
        )
        self.assertNotEqual(changed_template['tokenizer_identity'], identity['tokenizer_identity'])
        self.assertIsNone(_cache_identity_for(**{**arguments, 'model_sha256': '0' * 64}))
        self.assertIsNone(_cache_identity_for(**{**arguments, 'runtime_version': '0.3.37'}))
        self.assertIsNone(_cache_identity_for(**{**arguments, 'n_gpu_layers': 1}))

    def test_prompt_counter_uses_chat_formatter_and_actual_tokenizer_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'model.gguf'
            path.write_bytes(b'fake model marker')
            model = TokenCountingLlama()
            provider = LocalLlamaProvider(path, llama_factory=lambda **_: model, n_ctx=768)
            self.assertIsNone(provider.cache_identity)
            request = CompletionRequest(
                version='v1',
                system='Use only this evidence.',
                question='What is the GPU reservation?',
                temperature=0,
                max_tokens=48,
            )
            count = provider.count_prompt_tokens(request)
            tokenized, add_bos, special = model.tokenize_calls[0]
            self.assertEqual(count, len(tokenized.decode('utf-8').split()))
            self.assertFalse(add_bos)
            self.assertTrue(special)
            self.assertIn('Use only this evidence.', tokenized.decode('utf-8'))
            self.assertIn('What is the GPU reservation?', tokenized.decode('utf-8'))
            self.assertEqual(provider.context_size, 768)

    def test_missing_model_is_not_ready_and_gateway_explains_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.gguf"
            provider = LocalLlamaProvider(path, llama_factory=FakeLlama)
            self.assertFalse(provider.ready)
            self.assertIn("download_local_model.py", provider.readiness_error)
            with TestClient(create_app(provider, api_key="key")) as client:
                ready = client.get("/ready")
                self.assertEqual(ready.status_code, 503)
                self.assertEqual(ready.json()["provider"], "unavailable")
                self.assertIn("download_local_model.py", ready.json()["error"])
                response = client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": "Bearer key"},
                    json={"model": MODEL_ID, "messages": [{"role": "user", "content": "What is this?"}]},
                )
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["error"]["category"], "provider_unavailable")
                self.assertIn("download_local_model.py", response.json()["error"]["message"])

    def test_provider_uses_model_chat_template_and_token_usage(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            path.write_bytes(b"fake model marker")
            instances = []

            def factory(**kwargs):
                model = FakeLlama(**kwargs)
                instances.append(model)
                return model

            provider = LocalLlamaProvider(path, llama_factory=factory, n_ctx=2048)
            request = CompletionRequest(
                version="v1",
                system="Use only the supplied handbook excerpt.",
                question="What is the GPU reservation for students?",
                temperature=0,
                max_tokens=32,
            )
            result = asyncio.run(provider.complete_chat(request))
            self.assertTrue(provider.ready)
            self.assertEqual(provider.model_name, MODEL_ID)
            self.assertEqual(result.text, "2 hours")
            with TestClient(create_app(provider, api_key="key")) as client:
                response = client.post(
                    "/v1/chat/completions",
                    headers={"Authorization": "Bearer key"},
                    json={"model": MODEL_ID, "messages": [{"role": "user", "content": request.question}]},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["model"], MODEL_ID)
            self.assertEqual((result.prompt_tokens, result.completion_tokens), (37, 2))
            self.assertEqual(result.finish_reason, "stop")
            self.assertEqual(instances[0].calls[0]["messages"], [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.question},
            ])
            self.assertEqual(instances[0].calls[0]["max_tokens"], 32)
            self.assertEqual(instances[0].calls[0]["temperature"], 0)

    def test_cancelled_waiter_keeps_native_call_slot_until_worker_finishes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            path.write_bytes(b"fake model marker")

            class BlockingLlama(FakeLlama):
                def __init__(self, **kwargs):
                    super().__init__(**kwargs)
                    self.first_started = threading.Event()
                    self.first_finished = threading.Event()
                    self.second_entered_after_first = False

                def create_chat_completion(self, **kwargs):
                    question = kwargs["messages"][-1]["content"]
                    if question == "first":
                        self.first_started.set()
                        time.sleep(0.1)
                        self.first_finished.set()
                    else:
                        self.second_entered_after_first = self.first_finished.is_set()
                    return super().create_chat_completion(**kwargs)

            model = BlockingLlama()
            provider = LocalLlamaProvider(path, llama_factory=lambda **_: model)

            async def run():
                request = lambda question: CompletionRequest("v1", None, question, 0, 8)
                first = asyncio.create_task(provider.complete_chat(request("first")))
                self.assertTrue(await asyncio.to_thread(model.first_started.wait, 1))
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                await provider.complete_chat(request("second"))

            asyncio.run(run())
            self.assertTrue(model.second_entered_after_first)


if __name__ == "__main__":
    unittest.main()
