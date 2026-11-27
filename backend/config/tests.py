from unittest.mock import patch

from django.db import OperationalError
from django.test import Client, SimpleTestCase


class HealthTests(SimpleTestCase):
    def test_database_failure_returns_safe_unavailable(self):
        with patch('config.urls.connection') as database:
            database.cursor.side_effect = OperationalError('private credentials')
            response = Client().get('/api/health/', HTTP_HOST='localhost')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'unavailable'})
        self.assertNotContains(response, 'private credentials', status_code=503)

    def test_post_is_not_allowed(self):
        self.assertEqual(Client().post('/api/health/', HTTP_HOST='localhost').status_code, 405)
