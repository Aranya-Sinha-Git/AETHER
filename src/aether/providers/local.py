"""Optional local llama.cpp provider for a pinned GGUF instruction model."""
import asyncio
import os
from pathlib import Path
import threading
from typing import Any, Callable

from aether.providers import CompletionRequest, CompletionResult, ProviderUnavailable


MODEL_ID = 'qwen2.5-1.5b-instruct-q4_k_m'


class LocalLlamaProvider:
    """Run one local GGUF model through llama-cpp-python's chat tokenizer."""

    model_name = MODEL_ID

    def __init__(
        self,
        model_path: str | Path,
        *,
        n_ctx: int = 2048,
        n_threads: int | None = None,
        n_gpu_layers: int = 0,
        llama_factory: Callable[..., Any] | None = None,
    ) -> None:
        if n_ctx < 256 or n_gpu_layers < 0 or (n_threads is not None and n_threads < 1):
            raise ValueError('invalid llama.cpp settings')
        self.model_path = Path(model_path).expanduser()
        self._model = None
        self._lock = threading.Lock()
        self._inference_lock = asyncio.Lock()
        self._readiness_error = None
        if not self.model_path.is_file():
            self._readiness_error = (
                f'Local model file is missing at {self.model_path}. Download the pinned model '
                'with scripts/download_local_model.py or set AETHER_MODEL_PATH.'
            )
            return
        if llama_factory is None:
            try:
                from llama_cpp import Llama
            except (ImportError, OSError) as exc:
                self._readiness_error = (
                    'The local inference runtime is unavailable. Install the optional CPU '
                    'runtime with the command in docs/DEVELOPMENT.md '
                    f'(runtime import failed: {type(exc).__name__}).'
                )
                return
            llama_factory = Llama
        try:
            self._model = llama_factory(
                model_path=str(self.model_path),
                n_ctx=n_ctx,
                n_threads=n_threads or max(1, min(8, os.cpu_count() or 1)),
                n_gpu_layers=n_gpu_layers,
                verbose=False,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self._readiness_error = (
                f'Could not load the local GGUF model ({type(exc).__name__}). Verify the '
                'pinned file with scripts/download_local_model.py and check the optional '
                'llama.cpp runtime installation.'
            )

    @property
    def ready(self) -> bool:
        return self._model is not None

    @property
    def readiness_error(self) -> str | None:
        return self._readiness_error

    async def complete_chat(self, request: CompletionRequest) -> CompletionResult:
        if self._model is None:
            raise ProviderUnavailable(self._readiness_error or 'Local model is unavailable.')
        # Keep the single llama.cpp context bounded even if an HTTP waiter times
        # out: cancellation cannot stop a native call already running in a thread.
        await self._inference_lock.acquire()
        try:
            worker = asyncio.create_task(asyncio.to_thread(self._complete_chat, request))
        except Exception:
            self._inference_lock.release()
            raise
        worker.add_done_callback(lambda _: self._inference_lock.release())
        return await asyncio.shield(worker)

    def _complete_chat(self, request: CompletionRequest) -> CompletionResult:
        messages = []
        if request.system is not None:
            messages.append({'role': 'system', 'content': request.system})
        messages.append({'role': 'user', 'content': request.question})
        try:
            # A llama.cpp context is not shared by concurrent generation calls.
            with self._lock:
                response = self._model.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    stream=False,
                )
        except (OSError, RuntimeError, ValueError) as exc:
            raise ProviderUnavailable(f'Local inference failed ({type(exc).__name__}).') from exc
        try:
            choice = response['choices'][0]
            text = choice['message']['content']
            usage = response['usage']
            prompt_tokens = usage['prompt_tokens']
            completion_tokens = usage['completion_tokens']
            finish_reason = choice['finish_reason']
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderUnavailable('Local runtime omitted completion text or tokenizer usage.') from exc
        if (not isinstance(text, str) or not text.strip()
                or isinstance(prompt_tokens, bool) or not isinstance(prompt_tokens, int)
                or isinstance(completion_tokens, bool) or not isinstance(completion_tokens, int)
                or prompt_tokens < 0 or completion_tokens < 0):
            raise ProviderUnavailable('Local runtime returned invalid text or tokenizer usage.')
        return CompletionResult(text, finish_reason or 'stop', prompt_tokens, completion_tokens)
