import hashlib

from django.conf import settings
from django.contrib.staticfiles.views import serve
from django.utils.cache import get_conditional_response, patch_cache_control


class FrontendCacheMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.DEBUG and request.path_info.startswith(settings.STATIC_URL):
            # runserver's normal static wrapper skips middleware. The installed
            # runserver_nostatic app routes static requests through this handler.
            modified = request.META.pop('HTTP_IF_MODIFIED_SINCE', None)
            try:
                response = serve(request, request.path_info[len(settings.STATIC_URL):], insecure=True)
            finally:
                if modified is not None:
                    request.META['HTTP_IF_MODIFIED_SINCE'] = modified
            if response.status_code == 200 and getattr(response, 'file_to_stream', None):
                stream = response.file_to_stream
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                stream.seek(0)
                etag = f'"{digest}"'
                response['ETag'] = etag
                patch_cache_control(response, no_cache=True)
                conditional = get_conditional_response(request, etag=etag, response=response)
                if conditional is not response:
                    response.close()
                return conditional
            return response

        response = self.get_response(request)
        if response.get('Content-Type', '').startswith('text/html'):
            patch_cache_control(response, private=True, no_cache=True)
        elif request.path_info.startswith(('/api/auth/', '/api/account/', '/api/cart/', '/api/orders/', '/api/lists/')):
            patch_cache_control(response, private=True, no_store=True)
        return response
