"""Official SDK Streamable HTTP, stateless JSON responses, hosted by Django/WSGI."""
import asyncio
import json
import logging
from typing import Literal
from pydantic import StrictStr, StrictInt, StrictBool
from asgiref.sync import async_to_sync
from django.conf import settings
from django.db import DatabaseError, connections
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache
from . import mcp_config, mcp_tools, moderation
from .mcp_access import authenticate, consume, active
from .workflow import InputError
from .mcp_presentation import CLIENT_INSTRUCTIONS, START_MESSAGE, reply


def make_server(access_id):
    from mcp.server import MCPServer
    from mcp.types import CallToolResult, TextContent, ToolAnnotations
    server = MCPServer('Ская', version='1.2.0', instructions=CLIENT_INSTRUCTIONS)
    read = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)
    write = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False)
    submit = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True)

    def run(fn, *args):
        try:
            active(access_id)
            result = moderation.display(fn(access_id, *args))
            text = reply(result)
            return CallToolResult(content=[TextContent(type='text', text=text)], structured_content=result) if text else result
        except InputError as error:
            return CallToolResult(is_error=True, content=[TextContent(type='text', text=error.message)], structured_content={'error': error.message, 'status': error.status})
        except DatabaseError:
            return CallToolResult(isError=True, content=[TextContent(type='text', text='Сервис временно недоступен. Прочитайте состояние перед повтором действия.')])
        finally:
            connections.close_all()

    @server.prompt(name='skaya', title='Поговорить со Скаей', description='Начать или продолжить подбор домашнего интернета со Скаей без технических подробностей.')
    def skaya() -> str:
        return START_MESSAGE + ' Вызови skaya_dialogue_get и передай её реплику с пометкой «Ская:». ' + CLIENT_INSTRUCTIONS

    @server.tool(title='Позвать Скаю и продолжить разговор', annotations=read)
    def skaya_dialogue_get() -> dict:
        """Прочитать текущую беседу со Скаей, виртуальным помощником компании SkyNet: assistant, revision, результат и form. Без LLM и новых писем."""
        return run(mcp_tools.dialogue)

    @server.tool(title='Тарифы, акции и оборудование SkyNet', annotations=read)
    def skaya_catalogue() -> dict:
        """Действующие тарифы, акции, оборудование, ссылки source, даты и условия; общий суточный кеш."""
        return run(mcp_tools.catalogue)

    @server.tool(title='Найти адрес подключения', annotations=read)
    def skaya_address_suggest(query: StrictStr, housing: Literal['flat', 'house'] = 'flat') -> dict:
        """Найти точные адреса. Для проверки выбранного дома вызовите skaya_action housing, затем address."""
        return run(mcp_tools.suggest, query, housing)

    @server.tool(title='Передать вопрос Скае', annotations=write)
    def skaya_message(text: StrictStr, revision: StrictInt) -> dict:
        """Передать вопрос Скае, виртуальному помощнику компании SkyNet. Включая вопросы о ней и её компании в середине продолженной беседы: «какую компанию представляешь», «из какой ты компании», «чей ты помощник». Покажите полученный ответ от Скаи. Использует ту же логику, что сайт."""
        return run(mcp_tools.action, 'text', revision, text)

    @server.tool(title='Выбрать вариант номером или подписью', annotations=write)
    def skaya_choose(selection: StrictStr, revision: StrictInt) -> dict:
        """Передать явный выбор пользователя: selection=номер или точная подпись из form.options. Техническое action/value подставит сервер. Актуальный revision обязателен. Не выбирайте за пользователя."""
        return run(mcp_tools.choose, selection, revision)

    @server.tool(title='Заполнить шаг подбора', annotations=write)
    def skaya_action(action: Literal['start', 'address-topic', 'tariff-topic', 'promo', 'router-topic', 'housing', 'address', 'needs', 'tariff', 'router', 'equipment', 'request-code', 'verify-code', 'edit-address'],
                     revision: StrictInt, value: StrictStr = '', weak: StrictBool = False, channel: Literal['phone', 'email'] = 'phone') -> dict:
        """Выполнить выбранное пользователем действие формы. housing: flat/house; needs: basic/family/heavy; tariff/equipment: key из вариантов (own=свой роутер). request-code отправляет email реально или показывает демо-SMS, verify-code проверяет value. Заявка здесь недоступна: используйте отдельное подтверждение."""
        return run(mcp_tools.action, action, revision, value, weak, channel)

    @server.tool(title='Прислать итог и код подтверждения заявки', annotations=write)
    def skaya_application_prepare(revision: StrictInt) -> dict:
        """После показа итога и согласия пользователя отправить владельцу ключа письмо с итогом и одноразовым кодом. Повтор для тех же условий не отправляет письмо заново. Код не возвращается инструментом."""
        return run(mcp_tools.prepare, revision)

    @server.tool(title='Подтвердить тестовую заявку', annotations=submit)
    def skaya_application_submit(confirmation_id: StrictStr, confirmation_code: StrictStr, consent: StrictBool) -> dict:
        """Сохранить тестовую заявку с явным согласием и кодом, который пользователь прочитал в письме с итогом. Код связан с точными условиями; повтор возвращает прежнюю заявку. В SkyNet не отправляется."""
        return run(mcp_tools.submit, confirmation_id, confirmation_code, consent)
    return server


async def sdk_response(request, access_id, body):
    from mcp.server.transport_security import TransportSecuritySettings
    # An isolated stateless SDK app per HTTP request needs no persistent event loop/ASGI worker.
    server = make_server(access_id)
    origins = list(mcp_config.ALLOWED_ORIGINS) + (['http://127.0.0.1:4173', 'http://127.0.0.1:5173'] if settings.DEBUG else [])
    app = server.streamable_http_app(streamable_http_path=request.path, json_response=True, stateless_http=True,
        max_request_body_size=16000, transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=[request.get_host()], allowed_origins=origins))
    # Django has already validated the Host against ALLOWED_HOSTS. Do not forward the secret to SDK logs.
    headers = [(name.lower().encode(), value.encode('latin-1')) for name, value in request.headers.items()
               if name.lower() not in ('authorization', 'cookie')]
    scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1', 'method': request.method,
        'scheme': request.scheme, 'path': request.path, 'raw_path': request.path.encode(), 'root_path': '',
        'query_string': b'', 'server': (request.get_host().split(':')[0], 443 if request.is_secure() else 80),
        'client': (request.META.get('REMOTE_ADDR', '127.0.0.1'), 0), 'headers': headers}
    sent, messages = False, []
    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {'type': 'http.request', 'body': body, 'more_body': False}
        await asyncio.Event().wait()
    async def send(message):
        messages.append(message)
    async with app.router.lifespan_context(app):
        await app(scope, receive, send)
    start = next(message for message in messages if message['type'] == 'http.response.start')
    response = HttpResponse(b''.join(message.get('body', b'') for message in messages if message['type'] == 'http.response.body'), status=start['status'])
    for name, value in start['headers']:
        if name.lower() != b'content-length':
            response[name.decode()] = value.decode()
    return response


@csrf_exempt
@never_cache
def endpoint(request):
    try:
        request.get_host()
        origins = mcp_config.ALLOWED_ORIGINS + (('http://127.0.0.1:4173', 'http://127.0.0.1:5173') if settings.DEBUG else ())
        if request.headers.get('Origin') and request.headers['Origin'] not in origins:
            return HttpResponse(status=403)
        if request.GET:
            return HttpResponse('Ключ передаётся только в Authorization, не в URL.', status=400)
        if not settings.DEBUG and not request.is_secure():
            return HttpResponse('MCP требует HTTPS.', status=400)
        consume(request.META.get('REMOTE_ADDR', ''), 'protocol-ip', 1000)
        access = authenticate(request.headers.get('Authorization', ''))
        consume(access.id, 'protocol', 500)
        if request.method != 'POST':
            return HttpResponse(status=405, headers={'Allow': 'POST'})
        if request.content_type != 'application/json':
            return HttpResponse(status=415)
        if int(request.META.get('CONTENT_LENGTH') or '0') > 16000:
            return HttpResponse(status=413)
        body = request.body
        if len(body) > 16000:
            return HttpResponse(status=413)
        payload = json.loads(body)
        if not isinstance(payload, dict):
            return HttpResponse(status=400)
        # Logs never contain bearer keys, OTPs or tool arguments.
        logging.getLogger('mcp').setLevel(logging.WARNING)
        return async_to_sync(sdk_response)(request, access.id, body)
    except InputError as error:
        return JsonResponse({'error': error.message}, status=error.status,
                            headers={'WWW-Authenticate': 'Bearer realm="skaya"'} if error.status == 401 else {})
    except (ValueError, TypeError):
        return HttpResponse(status=400)
    except (ImportError, DatabaseError):
        return JsonResponse({'error': 'MCP временно недоступен.'}, status=503)
