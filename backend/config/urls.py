from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from . import api, skydmin_api
from .mcp_protocol import endpoint as mcp_endpoint


@require_GET
@never_cache
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse({'status': 'unavailable'}, status=503)
    return JsonResponse({'status': 'ok'})


urlpatterns = [path('api/health/', health), path('api/session/', api.session), path('api/event/', api.event), path('api/addresses/', api.address_suggestions), path('mcp', mcp_endpoint), path('mcp/', mcp_endpoint)]

urlpatterns += [
    path('api/skydmin/session/', skydmin_api.session),
    path('api/skydmin/login/start/', skydmin_api.login_start),
    path('api/skydmin/login/verify/', skydmin_api.login_verify),
    path('api/skydmin/logout/', skydmin_api.logout),
    path('api/skydmin/keys/', skydmin_api.keys),
    path('api/skydmin/keys/order/', skydmin_api.key_order),
    path('api/skydmin/keys/<uuid:key_id>/', skydmin_api.key_detail),
    path('api/skydmin/billing/', skydmin_api.billing),
    path('api/skydmin/instructions/', skydmin_api.instructions),
    path('api/skydmin/conversations/', skydmin_api.conversations),
    path('api/skydmin/conversations/<uuid:conversation_id>/', skydmin_api.conversation_detail),
    path('api/skydmin/conversations/<uuid:conversation_id>/summary/', skydmin_api.conversation_summary),
    path('api/skydmin/mcp/', skydmin_api.mcp_settings),
    path('api/skydmin/mcp/<uuid:access_id>/revoke/', skydmin_api.mcp_revoke),
    path('api/skydmin/audit/', skydmin_api.audit_log),
]


@require_GET
@never_cache
def skydmin_page(request):
    from pathlib import Path
    from django.conf import settings
    from django.http import FileResponse, HttpResponseRedirect, HttpResponse
    if not request.path.endswith('/'):
        return HttpResponseRedirect('/skydmin/')
    target = settings.BASE_DIR.parent / 'public' / 'skydmin' / 'index.html'
    if not target.is_file():
        return HttpResponse('Загрузите public/skydmin/index.html из сборки.', status=503)
    return FileResponse(target.open('rb'), content_type='text/html; charset=utf-8')


urlpatterns += [path('skydmin', skydmin_page), path('skydmin/', skydmin_page)]
