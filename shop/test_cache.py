import json
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from whitenoise.middleware import WhiteNoiseMiddleware

from .frontend import production_version, source_version


class FrontendCacheTests(SimpleTestCase):
    @override_settings(DEBUG=True)
    def test_development_static_files_validate_with_content_etags(self):
        first = self.client.get('/static/shop/app.js')
        self.assertEqual(first.status_code, 200)
        self.assertIn('no-cache', first['Cache-Control'])
        etag = first['ETag']
        first.close()
        unchanged = self.client.get('/static/shop/app.js', HTTP_IF_NONE_MATCH=etag)
        self.assertEqual(unchanged.status_code, 304)
        self.assertEqual(unchanged['ETag'], etag)
        self.assertIn('no-cache', unchanged['Cache-Control'])

    @override_settings(DEBUG=True)
    def test_html_and_release_endpoint_revalidate(self):
        page = self.client.get('/account/address')
        self.assertIn('no-cache', page['Cache-Control'])
        self.assertIn('private', page['Cache-Control'])
        self.assertContains(page, 'frontend-release')
        release = self.client.get('/api/frontend-version/')
        self.assertEqual(release.json()['version'], source_version())
        self.assertEqual(release.json()['interval'], settings.FRONTEND_UPDATE_INTERVAL * 1000)
        self.assertEqual(self.client.get('/api/frontend-version/', HTTP_IF_NONE_MATCH=release['ETag']).status_code, 304)

    def test_content_changes_change_release_even_when_file_size_is_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'shop/static/shop/test.js'
            path.parent.mkdir(parents=True)
            template = root / 'shop/templates/shop/app.html'
            template.parent.mkdir(parents=True)
            template.write_text('shell', encoding='utf8')
            path.write_text('one', encoding='utf8')
            with override_settings(BASE_DIR=root):
                first = source_version()
                path.write_text('two', encoding='utf8')
                self.assertNotEqual(first, source_version())

    @override_settings(DEBUG=True)
    def test_stale_etag_gets_new_content_not_a_false_304(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'probe.js'
            path.write_text('one', encoding='utf8')
            with override_settings(STATICFILES_DIRS=[folder]):
                finders.get_finder.cache_clear()
                try:
                    first = self.client.get('/static/probe.js')
                    etag = first['ETag']
                    modified = first['Last-Modified']
                    first.close()
                    path.write_text('two', encoding='utf8')
                    changed = self.client.get('/static/probe.js', HTTP_IF_NONE_MATCH=etag, HTTP_IF_MODIFIED_SINCE=modified)
                    self.assertEqual(changed.status_code, 200)
                    self.assertNotEqual(changed['ETag'], etag)
                    self.assertEqual(b''.join(changed.streaming_content), b'two')
                finally:
                    finders.get_finder.cache_clear()


class ProductionAssetTests(SimpleTestCase):
    def test_production_collection_hashed_assets_and_cache_headers(self):
        with tempfile.TemporaryDirectory() as folder:
            storages = {**settings.STORAGES, 'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage'}}
            with override_settings(DEBUG=False, STATIC_ROOT=folder, STORAGES=storages, WHITENOISE_AUTOREFRESH=False, WHITENOISE_USE_FINDERS=False):
                production_version.cache_clear()
                try:
                    call_command('collectstatic', interactive=False, verbosity=0)
                    path = staticfiles_storage.url('shop/app.js')
                    self.assertRegex(path, r'/static/shop/app\.[a-f0-9]{12}\.js')
                    from django.http import HttpResponseNotFound
                    from django.test import RequestFactory
                    middleware = WhiteNoiseMiddleware(lambda request: HttpResponseNotFound())
                    response = middleware(RequestFactory().get(path))
                    self.assertEqual(response.status_code, 200)
                    self.assertIn('immutable', response['Cache-Control'])
                    response.close()
                    page = self.client.get('/home')
                    self.assertEqual(page.status_code, 200)
                    self.assertContains(page, path)
                    self.assertIn('no-cache', page['Cache-Control'])
                    self.assertEqual(self.client.get('/api/frontend-version/').json()['version'], production_version())
                finally:
                    production_version.cache_clear()
