import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from django.conf import settings
from django.db import DatabaseError
from django.test import Client, TestCase, SimpleTestCase, override_settings


class HealthcheckTests(TestCase):
    def test_health_checks_database_without_login_or_caching(self):
        response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})
        self.assertEqual(response['Cache-Control'], 'no-store')
        self.assertEqual(self.client.head('/healthz/').status_code, 200)
        self.assertEqual(self.client.post('/healthz/').status_code, 405)

    def test_database_failure_returns_503_without_exposing_details(self):
        with patch('config.health.connection.cursor', side_effect=DatabaseError('private database path')):
            response = self.client.get('/healthz/')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'status': 'unavailable'})
        self.assertNotContains(response, 'private database path', status_code=503)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_internal_health_probe_works_with_https_redirect_enabled(self):
        self.assertEqual(self.client.get('/healthz/').status_code, 200)
        self.assertEqual(self.client.get('/home').status_code, 301)


class ContainerConfigurationTests(SimpleTestCase):
    def test_production_settings_accept_container_paths_hosts_and_proxy_options(self):
        environment = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'config.settings',
                       'DJANGO_DEBUG': 'false', 'DJANGO_SECRET_KEY': 'test-only-container-key',
                       'DJANGO_ALLOWED_HOSTS': 'shop.example, localhost',
                       'DJANGO_DB_ENGINE': 'sqlite', 'DJANGO_DB_PATH': '/data/test.sqlite3', 'DJANGO_MEDIA_ROOT': '/data/media',
                       'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://shop.example',
                       'DJANGO_TRUST_PROXY_HEADERS': 'true',
                       'DJANGO_SESSION_COOKIE_SECURE': 'true', 'DJANGO_CSRF_COOKIE_SECURE': 'true',
                       'DJANGO_CORS_ALLOW_ALL_ORIGINS': 'false'}
        script = "from django.conf import settings as s; import json; print(json.dumps({'debug':s.DEBUG,'db':str(s.DATABASES['default']['NAME']),'hosts':s.ALLOWED_HOSTS,'origins':s.CSRF_TRUSTED_ORIGINS,'proxy':s.SECURE_PROXY_SSL_HEADER,'session_secure':s.SESSION_COOKIE_SECURE,'csrf_secure':s.CSRF_COOKIE_SECURE,'cors':s.CORS_ALLOW_ALL_ORIGINS,'media':str(s.MEDIA_ROOT)}))"
        result = subprocess.run([sys.executable, '-c', script], env=environment, cwd=settings.BASE_DIR, capture_output=True, text=True, check=True)
        data = json.loads(result.stdout)
        self.assertFalse(data['debug'])
        self.assertEqual(Path(data['db']).as_posix(), '/data/test.sqlite3')
        self.assertEqual(data['hosts'], ['shop.example', 'localhost'])
        self.assertEqual(data['origins'], ['https://shop.example'])
        self.assertEqual(data['proxy'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertTrue(data['session_secure'])
        self.assertTrue(data['csrf_secure'])
        self.assertFalse(data['cors'])

    def test_server_start_migrates_then_execs_and_maintenance_commands_skip_migration(self):
        spec = importlib.util.spec_from_file_location('container_entrypoint', settings.BASE_DIR / 'docker/entrypoint.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'DJANGO_DB_ENGINE': 'sqlite', 'DJANGO_DB_PATH': str(Path(folder)/'db.sqlite3'), 'DJANGO_MEDIA_ROOT': str(Path(folder)/'media'), 'RUN_MIGRATIONS': 'true'}), patch.object(module.subprocess, 'run') as run, patch.object(module.os, 'execvp') as execute:
            args = ['gunicorn', 'config.wsgi:application']
            module.main(args)
            run.assert_called_once_with([sys.executable, 'manage.py', 'migrate', '--noinput'], check=True)
            execute.assert_called_once_with('gunicorn', args)
            run.reset_mock()
            module.main(['python', 'manage.py', 'createsuperuser'])
            run.assert_not_called()


class PublicAuthenticationTests(TestCase):
    def test_registration_requires_csrf_and_applies_django_password_validation(self):
        client = Client(enforce_csrf_checks=True)
        register = '/api/auth/register/'
        credentials = {'username': 'staging-customer', 'password': '12345678'}

        self.assertEqual(client.post(register, credentials).status_code, 403)
        client.get('/')
        csrf = client.cookies['csrftoken'].value
        self.assertEqual(client.post(register, credentials, HTTP_X_CSRFTOKEN=csrf).status_code, 400)

        credentials['password'] = 'river-arch-motif-passphrase'
        self.assertEqual(client.post(register, credentials, HTTP_X_CSRFTOKEN=csrf).status_code, 201)
        self.assertEqual(client.get('/api/auth/me/').json()['username'], 'staging-customer')

        other_client = Client(enforce_csrf_checks=True)
        login = '/api/auth/login/'
        self.assertEqual(other_client.post(login, credentials).status_code, 403)
        other_client.get('/')
        csrf = other_client.cookies['csrftoken'].value
        self.assertEqual(other_client.post(login, credentials, HTTP_X_CSRFTOKEN=csrf).status_code, 200)
