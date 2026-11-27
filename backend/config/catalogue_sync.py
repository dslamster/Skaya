"""One shared refresh attempt per Moscow calendar day; atomic publication and history."""
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from uuid import uuid4

from .models import CatalogueEntry, CatalogueSnapshot, CatalogueState
from . import catalogue_import


def ensure_catalogue(force=False):
    if not force and not settings.SKAYA_CATALOGUE_AUTO_REFRESH:
        return
    today = timezone.localdate()
    with transaction.atomic():
        CatalogueState.objects.get_or_create(pk=1)
        state = CatalogueState.objects.select_for_update().get(pk=1)
        if not force and state.last_attempt_date == today:
            return
        if state.snapshot_id is None:
            rows = list(CatalogueEntry.objects.values_list('data', flat=True))
            if rows:
                state.snapshot = CatalogueSnapshot.objects.create(status='seed', entries=rows,
                    warnings=['Первоначальный ручной снимок; автоматическая проверка ещё не выполнена.'])
        attempt = uuid4()
        state.last_attempt_date, state.status, state.attempt_id = today, 'refreshing', attempt
        state.save()
    # No row locks held while accessing the official site.
    try:
        entries, sources, warnings = catalogue_import.collect(timezone.localtime().isoformat())
    except Exception as error:
        reason = str(error)[:250] if isinstance(error, catalogue_import.SourceError) else type(error).__name__
        with transaction.atomic():
            state = CatalogueState.objects.select_for_update().get(pk=1)
            CatalogueSnapshot.objects.create(status='failed', error=reason)
            if state.attempt_id != attempt:
                return
            state.status = 'failed'
            state.save(update_fields=['status'])
        return
    with transaction.atomic():
        state = CatalogueState.objects.select_for_update().get(pk=1)
        if state.attempt_id != attempt:
            return
        snapshot = CatalogueSnapshot.objects.create(status='published', entries=entries, sources=sources, warnings=warnings)
        for entry in entries:
            CatalogueEntry.objects.update_or_create(key=entry['key'], defaults={'data': entry})
        state.snapshot, state.status = snapshot, 'ready'
        state.save(update_fields=['snapshot', 'status'])


def read_catalogue():
    state = CatalogueState.objects.select_related('snapshot').filter(pk=1).first()
    rows = state.snapshot.entries if state and state.snapshot else list(CatalogueEntry.objects.values_list('data', flat=True))
    dates = [row.get('snapshot_date') for row in rows if row.get('snapshot_date')]
    date = min(dates) if dates else None
    metadata = {'snapshot_date': date, 'status': state.status if state else 'seed',
            'stale': not date or date != timezone.localdate().isoformat() or bool(state and state.status == 'failed'),
            'revision': str(state.snapshot_id) if state and state.snapshot_id else None}
    return rows, metadata


def info():
    return read_catalogue()[1]
