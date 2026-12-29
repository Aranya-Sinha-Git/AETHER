"""Bounded, local-only S3 fixture gateway; no cache is implemented yet."""
import asyncio
import hmac
import json
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from aether.providers import CompletionRequest, CompletionProvider, UnknownQuestion
from aether.providers.fixture import IncompleteResponse


def create_app(provider: CompletionProvider | None, *, api_key, timeout=10.0, capacity=8, max_body=65536):
    if not api_key or timeout <= 0 or capacity < 1 or max_body < 1:
        raise ValueError('invalid gateway configuration')
    app = FastAPI()
    slots = asyncio.Semaphore(capacity)

    def error(status, category, message, request_id):
        return JSONResponse(status_code=status, content={'error': {'category': category, 'message': message, 'request_id': request_id}}, headers={'X-Aether-Request-Id': request_id})

    @app.get('/health')
    async def health():
        return {'status': 'live'}

    @app.get('/ready')
    async def ready():
        return JSONResponse(status_code=200 if provider is not None else 503, content={'provider': 'ready' if provider is not None else 'unavailable', 'cache': 'unavailable', 'compression': 'unavailable'})

    @app.post('/v1/chat/completions')
    async def completion(request: Request):
        rid = 'req-' + uuid.uuid4().hex
        auth = request.headers.get('authorization', '')
        if not hmac.compare_digest(auth.encode('utf-8'), ('Bearer ' + api_key).encode('utf-8')):
            return error(401, 'invalid_credentials', 'Invalid credentials.', rid)
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > max_body:
                return error(413, 'body_too_large', 'Request body exceeds limit.', rid)
            chunks.extend(chunk)
        try:
            body = json.loads(chunks)
        except (ValueError, UnicodeDecodeError):
            return error(400, 'malformed_request', 'Expected a JSON object.', rid)
        if not isinstance(body, dict):
            return error(400, 'malformed_request', 'Expected a JSON object.', rid)
        if set(body) - {'model', 'messages', 'temperature', 'max_tokens', 'stream'}:
            return error(422, 'unsupported_feature', 'Unsupported request option.', rid)
        if body.get('stream', False) is not False:
            return error(422, 'unsupported_feature', 'Streaming is unavailable.', rid)
        if body.get('model') != 'cedar-fixture':
            return error(400, 'invalid_model', 'Unknown model.', rid)
        messages = body.get('messages')
        if not isinstance(messages, list) or not messages:
            return error(400, 'malformed_request', 'A user message is required.', rid)
        if len(messages) not in (1, 2) or any(not isinstance(m, dict) for m in messages):
            return error(422, 'unsupported_feature', 'Only one user and an optional system message are supported.', rid)
        if [m.get('role') for m in messages] not in (['user'], ['system', 'user']) or any(set(m) != {'role', 'content'} or not isinstance(m.get('content'), str) for m in messages):
            return error(422, 'unsupported_feature', 'Only text messages are supported.', rid)
        temperature, max_tokens = body.get('temperature', 0), body.get('max_tokens', 256)
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 0 <= temperature <= 2 or isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 4096:
            return error(400, 'malformed_request', 'Invalid generation settings.', rid)
        version = request.headers.get('x-aether-corpus', 'v1')
        if version not in ('v1', 'v2'):
            return error(404, 'unknown_corpus', 'Unknown corpus version.', rid)
        mode = request.headers.get('x-aether-mode', 'off')
        if mode != 'off':
            return error(422, 'unsupported_feature', 'Only off mode is available.', rid)
        if provider is None:
            return error(503, 'provider_unavailable', 'Provider unavailable.', rid)
        provider_request = CompletionRequest(version, messages[0]['content'] if len(messages) == 2 else None, messages[-1]['content'], temperature, max_tokens)
        if slots.locked():
            return error(429, 'overloaded', 'Provider is busy.', rid)
        async with slots:
            try:
                result = await asyncio.wait_for(provider.complete_chat(provider_request), timeout=timeout)
            except UnknownQuestion:
                return error(422, 'unsupported_feature', 'Fixture question is not recognised.', rid)
            except TimeoutError:
                return error(504, 'provider_timeout', 'Provider timed out.', rid)
            except IncompleteResponse:
                return error(503, 'provider_unavailable', 'Provider returned an incomplete response.', rid)
        return JSONResponse(content={'id': rid, 'object': 'chat.completion', 'created': int(time.time()), 'model': 'cedar-fixture', 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': result.text}, 'finish_reason': result.finish_reason}], 'usage': {'prompt_tokens': result.prompt_tokens, 'completion_tokens': result.completion_tokens, 'total_tokens': result.prompt_tokens + result.completion_tokens}}, headers={'X-Aether-Cache': 'bypass', 'X-Aether-Reason': 'mode_off', 'X-Aether-Request-Id': rid})

    return app
