# Phone authentication scaffold

Installed in Django, with no models, migrations, active URLs, SMS calls or phone
login enabled. Current username/password authentication remains in place.

Structure:

- `providers/base.py`: SMS delivery interface and result type.
- `providers/loader.py`: loads the configured adapter; fails clearly if unset.
- `services.py`: reserved for OTP and account-linking business rules.
- `backends.py`: reserved for a future verified-phone authentication backend.
- `models.py`, `admin.py`, `views.py`, `urls.py`, `migrations/`: extension points.

After selecting the SMS service, add `providers/<service>.py` implementing
`SMSProvider`, then set
`PHONE_AUTH_SMS_PROVIDER=phone_auth.providers.<service>.<ProviderClass>`.
Adapters take no constructor arguments and read credentials from the environment.

When implementing authentication, use normalized unique verified phone
identities, securely generated expiring single-use challenges, hashed OTP
storage, resend/attempt limits, CSRF protection and transactional consumption.
Link or create accounts only after verification; existing contact numbers are
not proof of ownership. Keep delivery-provider code separate from login logic.
