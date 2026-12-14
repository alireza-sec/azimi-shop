from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

from .base import PaymentProvider


def get_payment_provider() -> PaymentProvider:
    path = settings.PAYMENTS_PROVIDER
    if not path:
        raise ImproperlyConfigured('No payment provider is configured. Set PAYMENTS_PROVIDER when a gateway is implemented.')
    provider = import_string(path)
    if not isinstance(provider, type) or not issubclass(provider, PaymentProvider):
        raise ImproperlyConfigured('PAYMENTS_PROVIDER must name a PaymentProvider subclass.')
    return provider()
