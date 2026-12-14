# Payments scaffold

Installed in Django, with no models, migrations, active URLs, payment methods,
gateway calls, or checkout integration yet. Existing orders are unchanged.

Structure:

- `providers/base.py`: provider contract and request/session/verification types.
- `providers/loader.py`: loads the configured adapter; fails clearly if unset.
- `services.py`: reserved for future transaction and order orchestration.
- `models.py`, `admin.py`, `views.py`, `urls.py`, `migrations/`: extension points.

For a future gateway, add `providers/<gateway>.py` implementing `PaymentProvider`,
then set `PAYMENTS_PROVIDER=payments.providers.<gateway>.<ProviderClass>`.
Adapters take no constructor arguments and read their own secrets from the
environment. Do not put API keys in source control.

When implementing the feature, add persisted payment attempts, expected amounts
and currency, ownership checks, idempotent verification, and server-side gateway
verification before updating an order. A callback URL alone never proves payment.
Amounts must distinguish toman from rial explicitly.
