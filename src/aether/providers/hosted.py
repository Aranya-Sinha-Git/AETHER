"""Hosted text-completion adapters. Responses are intentionally not cache-eligible."""
import re

import httpx

from aether.providers import CompletionRequest, CompletionResult, ProviderUnavailable


class HostedProvider:
    def __init__(self, provider: str, model_name: str, api_key: str, *, transport=None):
        if provider not in ('openai', 'anthropic', 'gemini') or not api_key:
            raise ValueError('A supported provider and its API key are required.')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', model_name or ''):
            raise ValueError('Provider model must be a valid model identifier.')
        self.provider, self.model_name, self._api_key = provider, model_name, api_key
        self._transport = transport

    @property
    def ready(self):
        # Configuration only; credentials and model access are checked on the first request.
        return True

    @property
    def readiness_error(self):
        return None

    async def complete_chat(self, request: CompletionRequest) -> CompletionResult:
        if self.provider == 'openai':
            url = 'https://api.openai.com/v1/chat/completions'
            headers = {'Authorization': 'Bearer ' + self._api_key}
            messages = ([{'role': 'system', 'content': request.system}] if request.system is not None else [])
            messages.append({'role': 'user', 'content': request.question})
            body = {'model': self.model_name, 'messages': messages, 'temperature': request.temperature, 'max_completion_tokens': request.max_tokens}
        elif self.provider == 'anthropic':
            url = 'https://api.anthropic.com/v1/messages'
            headers = {'x-api-key': self._api_key, 'anthropic-version': '2023-06-01'}
            body = {'model': self.model_name, 'messages': [{'role': 'user', 'content': request.question}], 'max_tokens': request.max_tokens, 'temperature': request.temperature}
            if request.system is not None:
                body['system'] = request.system
        else:
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{self.model_name}:generateContent'
            headers = {'x-goog-api-key': self._api_key}
            body = {'contents': [{'role': 'user', 'parts': [{'text': request.question}]}], 'generationConfig': {'temperature': request.temperature, 'maxOutputTokens': request.max_tokens}}
            if request.system is not None:
                body['systemInstruction'] = {'parts': [{'text': request.system}]}
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=55.0, follow_redirects=False, trust_env=False) as client:
                response = await client.post(url, headers=headers, json=body)
            if response.status_code != 200:
                raise ProviderUnavailable(f'{self.provider} API returned HTTP {response.status_code}; check credentials, model access and settings.')
            data = response.json()
            if self.provider == 'openai':
                choice = data['choices'][0]
                text, reason = choice['message']['content'], choice['finish_reason']
                prompt, output = data['usage']['prompt_tokens'], data['usage']['completion_tokens']
                reason = {'stop': 'stop', 'length': 'length'}.get(reason)
            elif self.provider == 'anthropic':
                blocks = data['content']
                if not blocks or any(block.get('type') != 'text' for block in blocks):
                    raise ValueError('unsupported content')
                text = ''.join(block['text'] for block in blocks)
                reason = {'end_turn': 'stop', 'max_tokens': 'length'}.get(data['stop_reason'])
                prompt, output = data['usage']['input_tokens'], data['usage']['output_tokens']
            else:
                choice = data['candidates'][0]
                parts = choice['content']['parts']
                if not parts or any(set(part) != {'text'} for part in parts):
                    raise ValueError('unsupported content')
                text = ''.join(part['text'] for part in parts)
                reason = {'STOP': 'stop', 'MAX_TOKENS': 'length'}.get(choice['finishReason'])
                prompt = data['usageMetadata']['promptTokenCount']
                output = data['usageMetadata']['totalTokenCount'] - prompt
            if not isinstance(text, str) or not text or reason is None or any(type(n) is not int or n < 0 for n in (prompt, output)):
                raise ValueError('invalid completion')
            return CompletionResult(text, reason, prompt, output)
        except httpx.TimeoutException as exc:
            raise TimeoutError('Provider timed out.') from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailable(f'{self.provider} API connection failed.') from exc
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderUnavailable(f'{self.provider} API returned an unsupported or incomplete response.') from exc
