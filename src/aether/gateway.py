"""Bounded fixture gateway with optional scoped exact reuse."""
import asyncio
from collections.abc import Mapping
from copy import deepcopy
from contextlib import asynccontextmanager
import logging
import hmac
import ipaddress
import sqlite3
from dataclasses import asdict
import json
import threading
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from aether.cache import CacheRecordError, fingerprint
from aether.coalescing import Coalescer, CoalescingOverload
from aether.cedar import RULES
from aether.compression import ContextBudgetExceeded, Passage, bm25s_available, compress_context, full_context
from aether.providers import CompletionRequest, CompletionProvider, ProviderUnavailable, UnknownQuestion
from aether.providers.fixture import FixtureProvider, IncompleteResponse
from aether.providers.local import LocalLlamaProvider
from aether.retrieval import EmbeddingRecord, cosine_top_k


class ProviderOverloaded(Exception):
    pass


class SourceChanged(Exception):
    pass


def _provider_cache_identity(provider):
    """Return cache identity only for provider types with reviewed guarantees."""
    if type(provider) is FixtureProvider:
        if provider.incomplete:
            return None
        return {
            'provider': 'cedar-fixture',
            'model_revision': 'cedar-fixture-v1',
            'tokenizer_identity': 'fixture-whitespace-v1',
        }
    if type(provider) is LocalLlamaProvider:
        identity = provider.cache_identity
        return identity if isinstance(identity, dict) else None
    return None


def create_app(
    provider: CompletionProvider | None,
    *,
    api_key=None,
    credentials=None,
    cache=None,
    timeout=10.0,
    capacity=8,
    max_body=65536,
    semantic_encoder=None,
    semantic_verifier=None,
    compression_documents=None,
    compression_encoder=None,
    compression_prompt_budget_tokens=320,
):
    if (not api_key and not credentials) or (api_key and credentials) or timeout <= 0 or capacity < 1 or max_body < 1:
        raise ValueError('invalid gateway configuration')
    if (
        isinstance(compression_prompt_budget_tokens, bool)
        or not isinstance(compression_prompt_budget_tokens, int)
        or compression_prompt_budget_tokens < 1
    ):
        raise ValueError('compression_prompt_budget_tokens must be a positive integer')
    if compression_documents is not None and (
        not isinstance(compression_documents, Mapping)
        or not compression_documents
        or any(
            version not in ('v1', 'v2')
            or not isinstance(passages, (tuple, list))
            or any(not isinstance(passage, Passage) for passage in passages)
            for version, passages in compression_documents.items()
        )
    ):
        raise ValueError('compression_documents must map corpus versions to Passage sequences')
    identities = credentials if credentials is not None else {api_key: ('local', 'local', False)}
    if any(not key or len(scope) != 3 for key, scope in identities.items()):
        raise ValueError('invalid credentials configuration')
    @asynccontextmanager
    async def lifespan(app):
        async def purge_loop():
            while True:
                try:
                    await asyncio.to_thread(cache.purge_expired)
                except sqlite3.Error:
                    logging.getLogger(__name__).warning('Cache expiry cleanup failed')
                await asyncio.sleep(min(60.0, max(.05, cache.ttl / 2)))
        task = asyncio.create_task(purge_loop()) if cache is not None else None
        try:
            yield
        finally:
            await coalescer.close()
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    app = FastAPI(lifespan=lifespan)
    slots = asyncio.Semaphore(capacity)
    compression_lock = threading.Lock()
    coalescer = Coalescer(max_pending=capacity)
    app.state.coalescer = coalescer
    configured_model = getattr(provider, 'model_name', 'cedar-fixture') if provider is not None else 'cedar-fixture'

    def error(status, category, message, request_id):
        return JSONResponse(status_code=status, content={'error': {'category': category, 'message': message, 'request_id': request_id}}, headers={'X-Aether-Request-Id': request_id})

    def identity(request):
        auth = request.headers.get('authorization', '').encode('utf-8')
        return next((scope for key, scope in identities.items()
                     if hmac.compare_digest(auth, ('Bearer ' + key).encode('utf-8'))), None)

    async def cache_call(operation, *args, expires, **kwargs):
        # SQLite's lock wait must never run on the event-loop thread. A timed-out
        # worker may continue briefly, so writes also receive their deadline.
        remaining = expires - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('request deadline exceeded')
        return await asyncio.wait_for(asyncio.to_thread(operation, *args, **kwargs), remaining)

    @app.delete('/admin/cache')
    async def clear_cache(request: Request):
        rid = 'req-' + uuid.uuid4().hex
        user = identity(request)
        try:
            local = bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
        except ValueError:
            local = False
        if user is None or not user[2] or not local:
            return error(401, 'invalid_credentials', 'Local administrator credentials required.', rid)
        async for chunk in request.stream():
            if chunk:
                return error(422, 'unsupported_feature', 'Cache scope is server-resolved.', rid)
        if cache is None:
            return error(503, 'cache_unavailable', 'Cache unavailable.', rid)
        try:
            deadline = time.monotonic() + timeout
            count = await cache_call(cache.clear, fingerprint(user[:2]), expires=deadline, deadline=deadline)
        except TimeoutError:
            return error(504, 'cache_timeout', 'Cache operation timed out.', rid)
        except sqlite3.Error:
            return error(503, 'cache_unavailable', 'Cache unavailable.', rid)
        return JSONResponse(content={'affected': count}, headers={'X-Aether-Request-Id': rid})

    @app.get('/health')
    async def health():
        return {'status': 'live'}

    @app.get('/ready')
    async def ready():
        provider_ready = provider is not None and bool(getattr(provider, 'ready', True))
        semantic_ready = (
            cache is not None
            and semantic_encoder is not None
            and semantic_verifier is not None
            and getattr(semantic_verifier, 'predictor', True) is not None
        )
        content = {
            'provider': 'ready' if provider_ready else 'unavailable',
            'cache': 'ready' if cache is not None else 'unavailable',
            'verified_reuse': 'ready' if semantic_ready and cache is not None else 'unavailable',
            'compression': (
                'ready'
                if compression_documents is not None
                and (compression_encoder is not None or semantic_encoder is not None)
                and provider_ready
                and isinstance(getattr(provider, 'context_size', None), int)
                and not isinstance(getattr(provider, 'context_size', None), bool)
                and getattr(provider, 'context_size', 0) > 0
                and callable(getattr(provider, 'count_prompt_tokens', None))
                and bm25s_available()
                else 'unavailable'
            ),
        }
        readiness_error = getattr(provider, 'readiness_error', None) if not provider_ready else None
        if readiness_error:
            content['error'] = readiness_error
        return JSONResponse(status_code=200 if provider_ready else 503, content=content)

    def respond(rid, result, cache_status, reason, *, upstream, context=None):
        usage = {'prompt_tokens': result['prompt_tokens'], 'completion_tokens': result['completion_tokens'],
                 'total_tokens': result['prompt_tokens'] + result['completion_tokens']}
        aether = {
            'upstream_usage': usage if upstream else {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0},
        }
        if context is not None:
            aether['context'] = context
        return JSONResponse(content={'id': rid, 'object': 'chat.completion', 'created': int(time.time()),
            'model': configured_model, 'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': result['text']},
            'finish_reason': result['finish_reason']}], 'usage': usage,
            'aether': aether},
            headers={'X-Aether-Cache': cache_status, 'X-Aether-Reason': reason, 'X-Aether-Request-Id': rid})

    @app.post('/v1/chat/completions')
    async def completion(request: Request):
        rid = 'req-' + uuid.uuid4().hex
        user = identity(request)
        if user is None:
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
        if body.get('model') != configured_model:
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
        mode = request.headers.get('x-aether-mode', 'exact' if cache is not None else 'off')
        if mode not in ('off', 'exact', 'verified'):
            return error(422, 'unsupported_feature', 'Only off, exact and verified modes are available.', rid)
        compression_mode = request.headers.get('x-aether-compression', 'off')
        if compression_mode not in ('off', 'on'):
            return error(422, 'unsupported_feature', 'X-Aether-Compression must be on or off.', rid)
        if compression_mode == 'on' and mode != 'off' and compression_documents is None:
            return error(503, 'compression_unavailable', 'No server-owned documentation is configured for compression.', rid)
        if mode in ('exact', 'verified') and cache is None:
            return error(503, 'cache_unavailable', 'Cache unavailable.', rid)
        if provider is None or not bool(getattr(provider, 'ready', True)):
            message = getattr(provider, 'readiness_error', None) if provider is not None else None
            return error(503, 'provider_unavailable', message or 'Provider unavailable.', rid)
        provider_request = CompletionRequest(version, messages[0]['content'] if len(messages) == 2 else None, messages[-1]['content'], temperature, max_tokens)
        deadline = time.monotonic() + timeout
        document_digest = None
        context_metadata = None
        if compression_documents is not None:
            passages = tuple(compression_documents.get(version, ()))
            if not passages:
                return error(404, 'unknown_corpus', 'No documentation is configured for this corpus version.', rid)
            token_counter = getattr(provider, 'count_prompt_tokens', None)
            if not callable(token_counter):
                return error(503, 'compression_unavailable', 'The provider cannot count its exact prompt tokens.', rid)
            context_limit = getattr(provider, 'context_size', None)
            if isinstance(context_limit, bool) or not isinstance(context_limit, int) or context_limit < 1:
                return error(503, 'compression_unavailable', 'The provider context limit is unavailable.', rid)
            compression_active = compression_mode == 'on' and mode != 'off'
            encoder = compression_encoder if compression_encoder is not None else semantic_encoder
            if compression_active and encoder is None:
                return error(503, 'compression_unavailable', 'The local evidence encoder is unavailable.', rid)

            def prepare_context():
                # The pinned embedding runtime is shared by requests; serialize
                # CPU selection in a worker so it cannot block the ASGI loop.
                with compression_lock:
                    if compression_active:
                        return compress_context(
                            provider_request,
                            passages,
                            encoder=encoder,
                            token_counter=provider,
                            prompt_budget_tokens=compression_prompt_budget_tokens,
                            context_limit_tokens=context_limit,
                        )
                    return full_context(
                        provider_request,
                        passages,
                        token_counter=provider,
                        context_limit_tokens=context_limit,
                    )

            try:
                variant = await asyncio.wait_for(
                    asyncio.to_thread(prepare_context),
                    timeout=max(0, deadline - time.monotonic()),
                )
            except TimeoutError:
                return error(504, 'compression_timeout', 'Context preparation timed out.', rid)
            except ContextBudgetExceeded as exc:
                return error(422, 'context_limit', str(exc), rid)
            except ProviderUnavailable as exc:
                return error(503, 'compression_unavailable', str(exc), rid)
            except ValueError as exc:
                return error(422, 'context_limit', str(exc), rid)
            except RuntimeError:
                return error(503, 'compression_unavailable', 'Evidence selection is unavailable.', rid)
            provider_request = variant.request
            context_metadata = {
                'strategy': variant.strategy,
                'selected_passage_ids': list(variant.passage_ids),
                'prompt_tokens': variant.prompt_tokens,
                'prompt_budget_tokens': variant.prompt_budget_tokens,
                'context_limit_tokens': variant.context_limit_tokens,
                'compression_requested': compression_mode == 'on' and mode != 'off',
            }
            document_digest = fingerprint([asdict(passage) for passage in passages])
        # The fixture provider must answer from the same snapshot we fingerprint.
        # Recheck the live source before replay or delivery after slow work.
        source_snapshot = deepcopy(RULES)
        corpus_digest = fingerprint(source_snapshot)
        scope = fingerprint(user[:2])
        # Only providers with an explicit, verified content identity and
        # deterministic settings are approved. Arbitrary implementations bypass.
        provider_identity = _provider_cache_identity(provider)
        eligible = mode in ('exact', 'verified') and temperature == 0 and provider_identity is not None
        encoder_revision = getattr(semantic_encoder, 'model_revision', None) or 'unavailable'
        predictor = getattr(semantic_verifier, 'predictor', None)
        verifier_revision = (
            getattr(semantic_verifier, 'model_revision', None)
            or getattr(predictor, 'model_revision', None)
            or 'unavailable'
        )
        verification_policy = fingerprint({
            'protected_facts': 'cedar-protected-facts-v1',
            'cosine_threshold': getattr(semantic_verifier, 'cosine_threshold', None),
            'entailment_threshold': getattr(semantic_verifier, 'entailment_threshold', None),
            'contradiction_ceiling': getattr(semantic_verifier, 'contradiction_ceiling', None),
            'allowed_topics': getattr(semantic_verifier, 'allowed_topics', ()),
        })
        partition_fields = {
            'scope': scope,
            'version': version,
            'corpus': corpus_digest,
            'server_document_digest': document_digest,
            'system': provider_request.system,
            'provider_identity': provider_identity,
            'temperature': temperature,
            'max_tokens': max_tokens,
            'policy': 'exact-v1',
        }
        if mode == 'verified':
            partition_fields.update({
                'retrieval_model_revision': encoder_revision,
                'verifier_model_revision': verifier_revision,
                'verification_policy': verification_policy,
            })
        partition_fingerprint = fingerprint(partition_fields)
        key_fields = {
            'scope': scope,
            'corpus_digest': corpus_digest,
            'server_document_digest': document_digest,
            'request': asdict(provider_request),
            'provider_identity': provider_identity,
            'policy': 'exact-v1',
        }
        if mode == 'verified':
            key_fields['semantic_partition'] = partition_fingerprint
        key = fingerprint(key_fields)
        def check_live_source():
            if fingerprint(RULES) != corpus_digest:
                raise SourceChanged()
            if document_digest is not None:
                current = tuple(compression_documents.get(version, ()))
                if fingerprint([asdict(passage) for passage in current]) != document_digest:
                    raise SourceChanged()

        generation = None
        query_vector = None
        semantic_reason = 'verified_miss'
        if eligible:
            try:
                generation = await cache_call(cache.generation, scope, expires=deadline)
                cached = await cache_call(cache.get, scope, key, expires=deadline)
            except TimeoutError:
                return error(504, 'cache_timeout', 'Cache operation timed out.', rid)
            except (sqlite3.Error, CacheRecordError):
                cached = None
                generation = None
            if cached is not None:
                if fingerprint(RULES) != corpus_digest:
                    return error(503, 'source_changed', 'Source changed during lookup.', rid)
                try:
                    current = await cache_call(cache.authorize_replay, scope, key, generation, cached, check_live_source, expires=deadline)
                except TimeoutError:
                    return error(504, 'cache_timeout', 'Cache operation timed out.', rid)
                except SourceChanged:
                    return error(503, 'source_changed', 'Source changed before delivery.', rid)
                except (sqlite3.Error, CacheRecordError):
                    current = False
                    generation = None
                if current:
                    return respond(rid, cached, 'exact', 'exact_hit', upstream=False, context=context_metadata)

        if mode == 'verified' and eligible and generation is not None:
            if semantic_encoder is None or semantic_verifier is None or encoder_revision == 'unavailable':
                semantic_reason = 'verifier_unavailable'
            else:
                async def semantic_call(operation):
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        return None
                    budget = min(2.0, max(0.01, remaining * 0.4))
                    try:
                        return await asyncio.wait_for(asyncio.to_thread(operation), budget)
                    except (TimeoutError, OSError, RuntimeError, ValueError, TypeError):
                        return None

                encoded_query = await semantic_call(lambda: semantic_encoder.encode([provider_request.question]))
                if encoded_query is None or getattr(encoded_query, 'shape', None) != (1, getattr(semantic_encoder, 'dimension', 0)):
                    semantic_reason = 'retrieval_unavailable'
                else:
                    query_vector = encoded_query[0]
                    try:
                        saved_candidates = await cache_call(
                            cache.semantic_candidates,
                            scope,
                            generation,
                            partition_fingerprint,
                            encoder_revision,
                            expires=deadline,
                        )
                    except TimeoutError:
                        semantic_reason = 'cache_timeout'
                        saved_candidates = []
                    except (sqlite3.Error, CacheRecordError):
                        semantic_reason = 'cache_unavailable'
                        saved_candidates = []
                    current_rows = {
                        row['key']: row
                        for row in saved_candidates
                        if row.get('source_revision') == corpus_digest
                        and row.get('embedding_model_revision') == encoder_revision
                    }
                    try:
                        records = [
                            EmbeddingRecord(
                                stable_id=row['key'],
                                partition=partition_fingerprint,
                                source_revision=row['source_revision'],
                                model_revision=row['embedding_model_revision'],
                                vector=row['embedding'],
                            )
                            for row in current_rows.values()
                        ]
                        hits = cosine_top_k(
                            query_vector,
                            records,
                            partition=partition_fingerprint,
                            current_source_revisions={key: corpus_digest for key in current_rows},
                            model_revision=encoder_revision,
                            k=5,
                        )
                    except (TypeError, ValueError):
                        semantic_reason = 'retrieval_unavailable'
                        hits = []
                    accepted = []
                    for hit in hits:
                        candidate = current_rows[hit.stable_id]
                        decision = await semantic_call(lambda candidate=candidate, hit=hit: semantic_verifier.verify(
                            candidate['question'], provider_request.question, cosine_similarity=hit.score
                        ))
                        if decision is None or getattr(decision, 'reason', '') == 'verifier_unavailable':
                            semantic_reason = 'verifier_unavailable'
                            accepted = []
                            break
                        if decision.accepted:
                            accepted.append(candidate)
                        elif semantic_reason == 'verified_miss':
                            semantic_reason = decision.reason
                    if accepted:
                        signatures = {
                            (candidate['result'].get('text'), tuple(candidate['result'].get('evidence_ids', ())))
                            for candidate in accepted
                        }
                        if len(signatures) > 1:
                            semantic_reason = 'conflicting_candidates'
                        elif semantic_reason != 'verifier_unavailable':
                            for candidate in accepted:
                                try:
                                    current = await cache_call(
                                        cache.authorize_replay,
                                        scope,
                                        candidate['key'],
                                        generation,
                                        candidate['result'],
                                        check_live_source,
                                        expires=deadline,
                                    )
                                except TimeoutError:
                                    return error(504, 'cache_timeout', 'Cache operation timed out.', rid)
                                except SourceChanged:
                                    return error(503, 'source_changed', 'Source changed before delivery.', rid)
                                except (sqlite3.Error, CacheRecordError):
                                    semantic_reason = 'cache_unavailable'
                                    break
                                if current:
                                    return respond(
                                        rid, candidate['result'], 'verified', 'verified_hit',
                                        upstream=False, context=context_metadata,
                                    )
                            if semantic_reason != 'cache_unavailable':
                                semantic_reason = 'invalidated_or_expired'

        async def generate(*, cache_result=True):
            if slots.locked():
                raise ProviderOverloaded()
            started = time.monotonic()
            async with slots:
                if type(provider) is FixtureProvider:
                    call = provider.complete_chat(provider_request, rules=source_snapshot)
                else:
                    call = provider.complete_chat(provider_request)
                result = await asyncio.wait_for(call, timeout=max(0, deadline - time.monotonic()))
            if type(provider) is FixtureProvider and fingerprint(RULES) != corpus_digest:
                raise SourceChanged()
            if document_digest is not None:
                check_live_source()
            value = asdict(result)
            stored = False
            if cache_result and eligible and generation is not None and result.finish_reason == 'stop':
                metadata = {
                    'partition_fingerprint': partition_fingerprint,
                    'question': provider_request.question,
                    'corpus_digest': corpus_digest,
                    'server_document_digest': document_digest,
                    'corpus_version': version,
                    'model_revision': provider_identity.get('model_revision', provider_identity['provider']),
                    'tokenizer_identity': provider_identity.get('tokenizer_identity', 'not-exposed'),
                    'provider_identity': provider_identity,
                    'evidence_ids': list(result.evidence_ids),
                    'generation_seconds': time.monotonic() - started,
                }
                if mode == 'verified' and query_vector is not None:
                    metadata['embedding'] = query_vector.tolist()
                    metadata['embedding_model_revision'] = encoder_revision
                try:
                    stored = await cache_call(
                        cache.put_if_current,
                        scope,
                        key,
                        generation,
                        value,
                        expires=deadline,
                        metadata=metadata,
                        deadline=deadline,
                    )
                except sqlite3.Error:
                    pass  # Cache outages do not prevent a fresh answer.
            return value, stored

        leader = True
        try:
            if eligible and generation is not None:
                (value, stored), leader = await coalescer.run((scope, generation, key), generate, timeout=max(0, deadline - time.monotonic()))
            else:
                value, stored = await generate()
            if not leader:
                try:
                    current_generation = await cache_call(cache.generation, scope, expires=deadline)
                    if current_generation != generation:
                        return error(503, 'invalidated', 'Shared result was invalidated.', rid)
                    # Truncated output is not stored and must not become a replay.
                    if value['finish_reason'] != 'stop' or not stored:
                        fresh, _ = await generate(cache_result=False)
                        reason = 'not_reusable' if value['finish_reason'] != 'stop' else 'cache_unavailable'
                        return respond(rid, fresh, 'bypass', reason, upstream=True, context=context_metadata)
                    current = await cache_call(cache.is_current, scope, key, generation, value, expires=deadline)
                except (sqlite3.Error, CacheRecordError):
                    # The store is authoritative; infer independently if it cannot
                    # validate the shared result instead of replaying uncertainty.
                    fresh, _ = await generate(cache_result=False)
                    return respond(
                        rid, fresh, 'bypass', 'cache_unavailable',
                        upstream=True, context=context_metadata,
                    )
                if not current:
                    return error(503, 'expired', 'Shared result is no longer reusable.', rid)
        except (ProviderOverloaded, CoalescingOverload):
            return error(429, 'overloaded', 'Provider is busy.', rid)
        except SourceChanged:
            return error(503, 'source_changed', 'Source changed during inference.', rid)
        except UnknownQuestion:
            return error(422, 'unsupported_feature', 'Fixture question is not recognised.', rid)
        except TimeoutError:
            return error(504, 'provider_timeout', 'Provider timed out.', rid)
        except IncompleteResponse:
            return error(503, 'provider_unavailable', 'Provider returned an incomplete response.', rid)
        except ProviderUnavailable as exc:
            return error(503, 'provider_unavailable', str(exc), rid)
        if type(provider) is FixtureProvider or document_digest is not None:
            try:
                check_live_source()
            except SourceChanged:
                return error(503, 'source_changed', 'Source changed before delivery.', rid)
        if not leader:
            try:
                if not await cache_call(cache.authorize_replay, scope, key, generation, value, check_live_source, expires=deadline):
                    return error(503, 'expired', 'Shared result is no longer reusable.', rid)
            except TimeoutError:
                return error(504, 'cache_timeout', 'Cache operation timed out.', rid)
            except SourceChanged:
                return error(503, 'source_changed', 'Source changed before delivery.', rid)
            except (sqlite3.Error, CacheRecordError):
                return error(503, 'cache_unavailable', 'Cannot validate shared result.', rid)
            return respond(rid, value, 'miss', 'coalesced', upstream=False, context=context_metadata)
        status = 'miss' if eligible and generation is not None else 'bypass'
        reason = (
            semantic_reason if mode == 'verified' and status == 'miss'
            else 'exact_miss' if status == 'miss'
            else 'cache_unavailable' if eligible
            else 'mode_off' if mode == 'off'
            else 'ineligible'
        )
        return respond(rid, value, status, reason, upstream=True, context=context_metadata)

    return app
