from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from .base import SMSProvider


def get_sms_provider() -> SMSProvider:
    path = settings.PHONE_AUTH_SMS_PROVIDER
    if not path:
        raise ImproperlyConfigured('No SMS provider is configured. Set PHONE_AUTH_SMS_PROVIDER when an adapter is implemented.')
    provider = import_string(path)
    if not isinstance(provider, type) or not issubclass(provider, SMSProvider):
        raise ImproperlyConfigured('PHONE_AUTH_SMS_PROVIDER must name an SMSProvider subclass.')
    return provider()
