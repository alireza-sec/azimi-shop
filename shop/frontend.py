"""The HTML pins a release; open clients compare it to the current release."""
import hashlib
from functools import lru_cache

from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage


def source_version():
    digest = hashlib.sha256()
    paths = [settings.BASE_DIR / 'shop' / 'templates' / 'shop' / 'app.html']
    paths += sorted((settings.BASE_DIR / 'shop' / 'static' / 'shop').rglob('*'))
    for path in paths:
        if path.is_file():
            digest.update(str(path.relative_to(settings.BASE_DIR)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:20]


@lru_cache(maxsize=1)
def production_version():
    # Manifest changes represent collected asset releases, including CSS-only edits.
    manifest_hash = staticfiles_storage.manifest_hash
    template = (settings.BASE_DIR / 'shop' / 'templates' / 'shop' / 'app.html').read_bytes()
    return hashlib.sha256(manifest_hash.encode() + template).hexdigest()[:20]


def release_config():
    return {
        # Django's test runner disables DEBUG without changing the configured
        # development storage. Select by storage capability as well as mode.
        'version': production_version() if not settings.DEBUG and hasattr(staticfiles_storage, 'manifest_hash') else source_version(),
        'interval': settings.FRONTEND_UPDATE_INTERVAL * 1000,
    }
