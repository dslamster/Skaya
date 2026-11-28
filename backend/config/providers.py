"""Bounded Cloud.ru -> LiteAI text-only fallback; no tools or external effects."""
import json
import re
import time
import uuid
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from .models import ModelKey, ModelUsage
from .model_keys import ensure_policy, secret_for, PROVIDERS, MAX_ACTIVE
from .dialogue import fallback, company_reply, self_model_question, COMPANY_REPLY
from . import assistant_instructions
from . import moderation


def complete(messages, *, conversation=None, purpose='dialogue', max_tokens=450, instructions_revision=None):
    """Bounded text completion with immutable per-attempt billing evidence."""
    ensure_policy()
    keys = list(ModelKey.objects.filter(enabled=True, deleted_at=None).order_by('position', 'created_at')[:MAX_ACTIVE])
    request_id = uuid.uuid4()
    configured = False
    for key in keys:
        secret = secret_for(key)
        if not secret or key.provider not in PROVIDERS:
            continue
        configured = True
        row = ModelUsage.objects.create(request_id=request_id, key=key, key_label=key.label,
            provider=key.provider, model=key.model, conversation=conversation, purpose=purpose, instructions_revision=instructions_revision,
            input_price=key.input_price, output_price=key.output_price, currency=key.currency)
        started = time.monotonic()
        status, error_code, text = 'error', '', None
        try:
            payload = json.dumps({'model': key.model, 'messages': messages, 'max_tokens': max_tokens}).encode()
            request = Request(PROVIDERS[key.provider]['base'] + '/chat/completions', data=payload,
                headers={'Authorization': 'Bearer ' + secret, 'Content-Type': 'application/json'})
            with urlopen(request, timeout=6) as response:
                data = json.loads(response.read(100000))
            usage = data.get('usage', {})
            def tokens(name):
                value = usage.get(name) if isinstance(usage, dict) else None
                return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 1000000000 else None
            row.input_tokens, row.output_tokens = tokens('prompt_tokens'), tokens('completion_tokens')
            if all(value is not None for value in (row.input_tokens, row.output_tokens, row.input_price, row.output_price)):
                row.cost = (row.input_price * row.input_tokens + row.output_price * row.output_tokens) / Decimal(1000000)
            choice = data['choices'][0]
            candidate = choice['message'].get('content')
            if choice.get('finish_reason') == 'stop' and isinstance(candidate, str) and candidate.strip():
                if moderation.contains(candidate):
                    status, error_code = 'invalid_response', 'inappropriate_language'
                else:
                    text = candidate.strip().replace(secret, '[ключ скрыт]')[:6000]
                    status = 'success'
            else:
                status, error_code = 'invalid_response', 'incomplete_text'
        except HTTPError as error:
            error_code = 'http_' + str(error.code)
        except (URLError, TimeoutError, OSError):
            status, error_code = 'uncertain', 'network_or_timeout'
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            status, error_code = 'invalid_response', 'invalid_payload'
        row.status, row.error_code = status, error_code
        row.latency_ms = min(2147483647, int((time.monotonic() - started) * 1000))
        row.save(update_fields=['status', 'error_code', 'latency_ms', 'input_tokens', 'output_tokens', 'cost'])
        if text:
            return {'text': text, 'provider': key.provider}
    return {'text': None, 'provider': 'unavailable' if configured or keys else 'rules'}


def answer(question, facts, context=None, *, conversation=None):
    context = context or {}
    if moderation.contains(question):
        return {'text':moderation.RESPECT_REPLY,'provider':'rules'}
    if self_model_question(question):
        return {'text':COMPANY_REPLY,'provider':'rules'}
    identity = company_reply(question)
    if identity:
        return {'text': identity, 'provider': 'rules'}
    question = re.sub(r'(?:\+?7|8)[\s()\d-]{10,}', '[телефон скрыт]', question)[:1200]
    question = re.sub(r'[^\s@]+@[^\s@]+', '[email скрыт]', question)
    question = re.sub(r'(?<!\d)\d{6}(?!\d)', '[код скрыт]', question)
    instructions, revision = assistant_instructions.effective(context=context, facts=facts)
    result = complete([{'role': 'system', 'content': instructions}, {'role': 'user', 'content': question}], conversation=conversation, instructions_revision=revision)
    if not result['text']:
        result['text'] = fallback(question, facts, context)
    if moderation.contains(result['text']):
        result = {'text':moderation.SAFE_REPLY, 'provider':'rules'}
    return result
