from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.urls import path
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from . import api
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
