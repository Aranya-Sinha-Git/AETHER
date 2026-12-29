"""Optional local llama.cpp provider for a pinned GGUF instruction model."""
import asyncio
import hashlib
from importlib.metadata import PackageNotFoundError, version as package_version
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable

from aether.providers import CompletionRequest, CompletionResult, ProviderUnavailable


MODEL_ID = 'qwen2.5-1.5b-instruct-q4_k_m'
PINNED_MODEL_FILENAME = 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
PINNED_MODEL_SIZE = 1117320736
PINNED_MODEL_SHA256 = '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'
PINNED_MODEL_REVISION = '91cad51170dc346986eccefdc2dd33a9da36ead9'
PINNED_RUNTIME_VERSION = '0.3.38'

GENERATION_DEFAULTS = {
    'top_p': 0.95,
    'top_k': 40,
    'min_p': 0.05,
    'typical_p': 1.0,
    'presence_penalty': 0.0,
    'frequency_penalty': 0.0,
    'repeat_penalty': 1.0,
    'seed': 0,
}


def _canonical_sha256(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _cache_identity_for(
    *, model_sha256: str, n_ctx: int, n_threads: int, n_gpu_layers: int,
    runtime_version: str, chat_template: str, eos_token: str, bos_token: str,
    add_generation_prompt: bool, stop_token_ids: list[int] | None,
) -> dict[str, Any] | None:
    """Build an identity only for the pinned GGUF and supported CPU runtime."""
    if (
        model_sha256 != PINNED_MODEL_SHA256
        or runtime_version != PINNED_RUNTIME_VERSION
        or n_gpu_layers != 0
        or not chat_template
    ):
        return None
    template_sha256 = _canonical_sha256({
        'template': chat_template,
        'eos_token': eos_token,
        'bos_token': bos_token,
        'add_generation_prompt': add_generation_prompt,
        'stop_token_ids': stop_token_ids,
    })
    tokenizer_identity = _canonical_sha256({
        'source': 'tokenizer embedded in pinned GGUF',
        'model_sha256': model_sha256,
        'chat_template_sha256': template_sha256,
        'runtime': f'llama-cpp-python/{runtime_version}',
    })
    return {
        'provider': 'llama-cpp-python',
        'model_id': MODEL_ID,
        'model_revision': f'Qwen/Qwen2.5-1.5B-Instruct-GGUF@{PINNED_MODEL_REVISION}',
        'model_sha256': model_sha256,
        'runtime_version': runtime_version,
        'tokenizer_identity': tokenizer_identity,
        'chat_template_sha256': template_sha256,
        'context_size': n_ctx,
        'threads': n_threads,
        'gpu_layers': n_gpu_layers,
        'temperature_policy': 'request temperature must equal zero',
        'generation_defaults': dict(GENERATION_DEFAULTS),
    }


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
        if (
            isinstance(n_ctx, bool) or not isinstance(n_ctx, int) or n_ctx < 256
            or isinstance(n_gpu_layers, bool) or not isinstance(n_gpu_layers, int) or n_gpu_layers < 0
            or (n_threads is not None and (
                isinstance(n_threads, bool) or not isinstance(n_threads, int) or n_threads < 1
            ))
        ):
            raise ValueError('invalid llama.cpp settings')
        self.model_path = Path(model_path).expanduser()
        self.context_size = n_ctx
        self.n_threads = n_threads or max(1, min(8, os.cpu_count() or 1))
        self.n_gpu_layers = n_gpu_layers
        self._model = None
        self._lock = threading.Lock()
        self._inference_lock = asyncio.Lock()
        self._calls = 0
        self._cache_identity = None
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
                n_threads=self.n_threads,
                n_gpu_layers=n_gpu_layers,
                verbose=False,
            )
            self._cache_identity = self._validated_cache_identity()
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

    @property
    def cache_identity(self) -> dict[str, Any] | None:
        """Return a copy of the verified pinned-model identity, or None."""
        return json.loads(json.dumps(self._cache_identity)) if self._cache_identity is not None else None

    @property
    def calls(self) -> int:
        """Count native generation attempts for reproducible local demos."""
        with self._lock:
            return self._calls

    def _validated_cache_identity(self) -> dict[str, Any] | None:
        if self.n_gpu_layers != 0 or self.model_path.name != PINNED_MODEL_FILENAME:
            return None
        digest = hashlib.sha256()
        try:
            if self.model_path.stat().st_size != PINNED_MODEL_SIZE:
                return None
            with self.model_path.open('rb') as model_file:
                for chunk in iter(lambda: model_file.read(1024 * 1024), b''):
                    digest.update(chunk)
            runtime_version = package_version('llama-cpp-python')
        except (OSError, PackageNotFoundError):
            return None
        formatter = self._chat_formatter()
        template = getattr(formatter, 'template', None)
        eos_token = getattr(formatter, 'eos_token', None)
        bos_token = getattr(formatter, 'bos_token', None)
        if not isinstance(template, str) or not isinstance(eos_token, str) or not isinstance(bos_token, str):
            return None
        stop_token_ids = getattr(formatter, 'stop_token_ids', None)
        if stop_token_ids is not None:
            stop_token_ids = sorted(stop_token_ids)
        return _cache_identity_for(
            model_sha256=digest.hexdigest(),
            n_ctx=self.context_size,
            n_threads=self.n_threads,
            n_gpu_layers=self.n_gpu_layers,
            runtime_version=runtime_version,
            chat_template=template,
            eos_token=eos_token,
            bos_token=bos_token,
            add_generation_prompt=bool(getattr(formatter, 'add_generation_prompt', False)),
            stop_token_ids=stop_token_ids,
        )

    def _chat_formatter(self):
        handler = getattr(self._model, 'chat_handler', None)
        if handler is None:
            handlers = getattr(self._model, '_chat_handlers', None)
            chat_format = getattr(self._model, 'chat_format', None)
            handler = handlers.get(chat_format) if isinstance(handlers, dict) else None
        formatters = []
        for cell in getattr(handler, '__closure__', None) or ():
            try:
                contents = cell.cell_contents
            except ValueError:
                continue
            if callable(contents) and hasattr(contents, 'template') and hasattr(contents, 'add_generation_prompt'):
                formatters.append(contents)
        return formatters[0] if len(formatters) == 1 else None

    def count_prompt_tokens(self, request: CompletionRequest) -> int:
        """Count the exact formatted chat prompt without running inference.

        llama-cpp-python's chat handler closes over the formatter that is also
        used by create_chat_completion. The optional runtime is pinned, so the
        adapter reads that formatter and follows its tokenizer flags exactly.
        Unsupported handler shapes fail closed instead of estimating tokens.
        """
        if self._model is None:
            raise ProviderUnavailable(self._readiness_error or 'Local inference model is unavailable.')
        messages = []
        if request.system is not None:
            messages.append({'role': 'system', 'content': request.system})
        messages.append({'role': 'user', 'content': request.question})
        formatter = self._chat_formatter()
        if formatter is None:
            raise ProviderUnavailable('The local chat template does not expose a countable formatter.')
        try:
            formatted = formatter(
                messages=messages,
                functions=None,
                function_call=None,
                tools=None,
                tool_choice=None,
                temperature=request.temperature,
                top_p=0.95,
                top_k=40,
                min_p=0.05,
                typical_p=1.0,
                stream=False,
                stop=[],
                seed=None,
                response_format=None,
                max_tokens=request.max_tokens,
                presence_penalty=0.0,
                frequency_penalty=0.0,
                repeat_penalty=1.0,
                tfs_z=1.0,
                mirostat_mode=0,
                mirostat_tau=5.0,
                mirostat_eta=0.1,
                model=self.model_name,
            )
            with self._lock:
                tokens = self._model.tokenize(
                    formatted.prompt.encode('utf-8'),
                    add_bos=not formatted.added_special,
                    special=True,
                )
        except (AttributeError, OSError, RuntimeError, TypeError, ValueError) as exc:
            raise ProviderUnavailable(
                f'Could not count the local chat prompt ({type(exc).__name__}).'
            ) from exc
        if not isinstance(tokens, (list, tuple)) or any(
            isinstance(token, bool) or not isinstance(token, int) for token in tokens
        ):
            raise ProviderUnavailable('The local tokenizer returned invalid prompt tokens.')
        return len(tokens)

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
                self._calls += 1
                response = self._model.create_chat_completion(
                    messages=messages,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    stream=False,
                    **GENERATION_DEFAULTS,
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
