# Shop

## Production at azimi-shop.ir

Use the [production deployment guide](docs/production.md) for the Docker Compose
stack with Caddy HTTPS, Gunicorn, and PostgreSQL. The Docker commands below use the
local SQLite stack.

## Docker

The image runs Django and the existing Vue frontend together with Gunicorn and
WhiteNoise. Production CSS/JS are collected during the image build. SQLite lives
at `/data/db.sqlite3` in the `shop_data` named volume, outside the image. The image
runs as user 10001; application code stays owned by root. Product pictures
currently use external URLs; `/data/media` is reserved for future uploads, which
will need a media-serving configuration when uploads are implemented.

Install Docker Desktop with Linux containers and Docker Compose enabled. Then:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(64))"
# Paste the generated value into DJANGO_SECRET_KEY in .env.
docker compose config --quiet
docker compose up --build -d
docker compose exec web python manage.py createsuperuser
```

Open `http://localhost:8000/`, `/crm/`, or `/admin/`. Compose reads `.env`; normal
non-Docker Django commands continue to use the shell environment. Keep `.env`
private. It and the local virtualenv, SQLite files, backups, and Git history are
excluded from the image. Compose refuses to start without a secret key.

The default container uses `DEBUG=false`, one Gunicorn worker, four threads, and
same-origin requests. Gunicorn is a Linux-only dependency on Windows installs.
Schema migrations run before the web server starts; a failed migration stops the
container. Set `RUN_MIGRATIONS=false` only when running migrations separately.
Use one web replica with SQLite. Switching to multiple replicas requires a shared
database and a coordinated migration step.

For development with source mounts, automatic Python reloads, and the existing
frontend ETag/update detection:

```powershell
docker compose -f compose.yaml -f compose.dev.yaml up --build
```

Edit `.env` to change `SHOP_PORT`. For phone access on the same Wi-Fi, set
`SHOP_BIND_ADDRESS=0.0.0.0`, add the computer's current Wi-Fi IP to
`DJANGO_ALLOWED_HOSTS`, and add `http://IP:PORT` to
`DJANGO_CSRF_TRUSTED_ORIGINS`. Allow that port through the local firewall.
Keep the localhost entries for access from this computer.

For an HTTPS deployment, set the real domain in `DJANGO_ALLOWED_HOSTS`, put the
HTTPS origin in `DJANGO_CSRF_TRUSTED_ORIGINS`, and enable the three secure
redirect/cookie options in `.env`. Terminate TLS at a reverse proxy and keep the
application port private. Enable `DJANGO_TRUST_PROXY_HEADERS` only if that proxy
replaces `X-Forwarded-Proto` and clients cannot reach Gunicorn directly. For a
proxy running in Docker, connect it to the web service's network and forward to
`web:8000`. Health checks use `/healthz/`, check database connectivity, and remain
available over the container's internal HTTP connection.

Useful commands:

```powershell
docker compose logs -f web
docker compose exec web python manage.py check --deploy
docker compose exec web python manage.py prune_list_snapshots
docker compose down
# Rebuild after production code changes:
docker compose up --build -d
```

`docker compose down` keeps the data volume; `docker compose down -v` deletes it.
The first container starts with a fresh database: your current local `db.sqlite3`
is deliberately not imported or modified. Back up a running container's database
consistently using SQLite's backup API, then copy the backup out of the volume:

```powershell
New-Item -ItemType Directory -Force backups
docker compose exec web python -c "import sqlite3; source=sqlite3.connect('/data/db.sqlite3'); target=sqlite3.connect('/data/shop-backup.sqlite3'); source.backup(target); target.close(); source.close()"
docker compose cp web:/data/shop-backup.sqlite3 ./backups/shop-docker.sqlite3
```

Run `prune_list_snapshots` daily through your deployment scheduler. SQLite snapshots
and customer data persist across container restarts and image rebuilds.
Deployment references: [Django settings](https://docs.djangoproject.com/en/5.2/ref/settings/),
[Compose environment variables](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/),
and [Gunicorn package](https://pypi.org/project/gunicorn/).

## Future integration apps

Two provider-neutral Django apps are installed as scaffolds:

- [`payments`](payments/README.md): future payment gateways and verification.
- [`phone_auth`](phone_auth/README.md): future phone-number login/signup and SMS.

They contain app configuration, empty model/admin/view/URL modules, migration
packages, service placeholders, and abstract provider contracts with configurable
loaders. Neither app exposes endpoints or changes current ordering/login flows.
No gateway or SMS provider is configured, and no database migration is required.

## Store management

The `/crm/` dashboard and its product/category/order forms are Persian and RTL.
Adding a product from the CRM products section opens an animated dialog (a
bottom sheet on phones). The form loads and saves in place with Persian validation;
successful saves insert the product row and update the count without navigation.
Closing and reopening keeps an unfinished draft. The original standalone form
remains available for direct links and browsers without dialog support.
Only active staff can access these views. Anonymous requests go to staff login;
authenticated customers receive 403 for both GET and POST requests. CRM form
validation runs in Persian without changing the rest of the site's locale.

The store now includes product galleries (`ProductImage`), audit timelines
(`OrderStatusHistory`), inventory movements (`StockMovement`), singleton
`StoreSettings`, configurable `DeliveryMethod` records, and scheduled
`FeaturedBanner` records. Manage these in `/admin/`. The CRM still provides
quick product/category edits and an order editor; stock edits and status changes
from either supported interface use the same inventory and audit rules.

- Product galleries use image URLs, alt text, ordering, and an optional cover.
  Existing product image URLs remain usable as a fallback. Set gallery images
  in the product admin. When replacing a cover, clear the previous cover first.
- Products have optional unique SKUs and a sale-unit label; quantities are still
  whole units/packages. Variants and fractional stock are not enabled.
- Categories support parent categories and display order; forms reject cycles.
- Store settings control branding, contact details, announcements, ordering
  availability, and minimum merchandise subtotal. Public settings, active delivery
  methods, and currently scheduled banners are served by `/api/store/`.
- Delivery fees are calculated by the server. Orders snapshot delivery name,
  fee, instructions, recipient details, SKU, unit, product name, and price.
  A free store-delivery method is initialized. Pickup starts disabled; configure
  the store address and enable pickup when ready.
- Status transitions are pending → confirmed → processing → shipped → delivered,
  with processing → delivered also supported for pickup. Pre-shipment orders
  can be cancelled. Cancellation restores stock exactly once. Cancelled/delivered
  orders cannot reopen, and shipped orders require a future returns workflow
  rather than cancellation. Use CRM or admin status actions, not direct database
  updates, for transitions.
- Inventory changes through product saves are recorded with balances; checkout
  and cancellation record their order and actor. Admin/CRM edits record the staff
  actor. Audit entries and submitted order line items are read-only in admin.
  Bulk ORM `update()` or raw SQL bypasses these rules and is not a supported
  inventory-editing interface.
- Customer notes and internal staff notes are separate. Historical notes were
  ambiguous, so migration preserves them in internal notes and clears their
  public copy. Existing inventory receives an opening balance, and existing orders
  receive a baseline event at their last update time. Past cancellations are
  not restocked retroactively, to avoid duplicating manual inventory corrections.

New gallery, announcement, delivery-option and timeline UI includes animations
and respects reduced-motion preferences. Bottom navigation is unchanged.

Persian RTL family storefront backed by Django and Django REST Framework.

Customers create an account, add in-stock products to a cart, and submit an
order request with their address and phone number. It intentionally has no
payment gateway: the family can confirm the order and arrange payment directly.

## Run

```powershell
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` for the storefront and `/admin/` for the English CRM.

## Preview on a phone over Wi-Fi

Connect the computer and phone to the same Wi-Fi, then run:

```powershell
.\start-lan.ps1
```

Open the URL printed by the launcher on your phone. The launcher detects the
Wi-Fi IPv4 address, allows that exact Django host, and binds the development
server to that adapter. Keep the terminal open; Ctrl+C stops sharing. If your
adapter has another name, pass `-InterfaceAlias 'Wi-Fi 2'`. Use `-Port 8001` if
port 8000 is already occupied. Windows Firewall must allow inbound TCP on the
chosen port from your local subnet. This is a development preview on trusted Wi-Fi.
To configure the scoped firewall rule, run `.\allow-lan-firewall.ps1` once in
an Administrator PowerShell. Pass the same `-Port` and `-InterfaceAlias` options
if you changed them in the launcher.

Use `/admin/` for Django's full administration or `/crm/` for the lightweight
order and inventory dashboard. Checkout reserves inventory atomically, so an
unsuccessful checkout never creates a partial order.

## Storefront app

The mobile-first Vue app uses reusable product image, card, and list components.
Its HTML shell is `shop/templates/shop/app.html`; styles and logic live in
`shop/static/shop/app.css` and `shop/static/shop/app.js`.

Product links (`/product/product-slug`), category filters, search terms, and
sorting are shareable and work with browser back/forward without page reloads.
Navigation uses the History API with clean paths. Django serves the app shell
for the explicit storefront routes so refreshing a product or account page works;
API, CRM, admin, and unknown routes keep their normal server behavior.
The featured carousel selects up to five products, prioritizing discounts,
and supports swipes, previous/next buttons, and slide indicators. Product images
load lazily and have a fallback when absent or broken. Featured and detail images
use eager loading. Add products and image URLs through the CRM or Django admin.

Search matches product names, descriptions, and category names, normalizing
Persian/Arabic letter variants. The catalog is fetched once and filtered locally
for instant results; this is intended for a small family-store catalog.
Vue is currently loaded from a pinned CDN URL, so first load needs internet.

## Frontend caching and release updates

Development is the default. Static CSS/JS keep their URLs and use `no-cache`
with SHA-256 content ETags. Normal browser reloads revalidate assets; unchanged
files return 304 and changed content returns 200. The installed WhiteNoise
`runserver_nostatic` app ensures static requests pass through the development
cache middleware. HTML is private and revalidated; account/cart/order APIs are
private and use `no-store`.

Open clients check `/api/frontend-version/` every 5 seconds in development,
every 60 seconds in production, and when the page becomes visible, regains
focus, or reconnects. Hidden tabs skip network polling. The loaded HTML pins
its release version, so even changes deployed before the first poll are detected.
Development versions derive from frontend content; production versions derive
from the collected manifest and HTML template, fixed for the lifetime of the
server process. Restart all app workers when deploying a new release.

An animated Persian update notice offers **Update** or **Later**. Reloading is
never automatic. After a form has been edited, an additional confirmation warns
about unsaved changes (conservatively, even if the form was subsequently saved).
Reload is blocked during active saves. Reduced-motion preferences are respected.
No service worker or offline cache is installed.

### Test production behavior locally

Use a separate terminal; this does not change the default development mode:

```powershell
$env:DJANGO_DEBUG = 'false'
$env:DJANGO_SECRET_KEY = 'replace-with-a-long-random-local-preview-secret'
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8001 --noreload
```

Production uses WhiteNoise compression and content-hashed filenames with
long-lived immutable caching; HTML and the release endpoint still revalidate.
Page URLs remain unchanged. `collectstatic` must run before starting workers.
Deploy the HTML, manifest, and assets together and keep earlier hashed assets
available while clients still reference them; do not clear old asset releases
during a rolling deployment. The local preview server is for testing only;
use a production WSGI server and HTTPS for the real deployment. Set
`DJANGO_ALLOWED_HOSTS` and a private `DJANGO_SECRET_KEY` in the environment.

Tests exercise development 200/304 behavior, content changes, release checks,
and a temporary production asset build without changing the running dev mode.

The account area has Orders, Personal info, and Address sections, with mobile
settings screens and a right-side menu on desktop. Account routes such as
`/account/info` support back/forward navigation. Profile fields and the default
shipping address are saved per user via `/api/account/profile/`, and prefill
checkout. Account components and styles are in `shop/static/shop/account.js`
and `shop/static/shop/account.css`.

Customers can keep multiple shipping addresses in their account, edit each one,
and choose a default. The first address is automatically the default. The address
book API is `/api/account/addresses/`, with edits and default selection at
`/api/account/addresses/<id>/`. Existing single addresses are preserved during
migration. Checkout prefills the default address; existing orders retain their
original shipping details.

Verification:

```powershell
python manage.py test
node --test shop/frontend.test.cjs
```

Storefront products, search results, category grids, customer orders, addresses,
and CRM product/order/category/user tables use snapshot pagination. Public and
account lists have 12 rows per page; CRM tables have 20. Django's `Paginator`
creates durable JSON pages in `ListSnapshotPage`, rather than sending the entire
list to the phone. Ordering, search, and category filtering happen on the server.

`POST /api/lists/<scope>/` creates or reuses a snapshot. Fetch a frozen page with
`GET /api/lists/<scope>/<uuid>/?page=2`; `?check=1` reports displayed-data changes.
The shared `SnapshotPager` keeps only current/previous/next pages per list,
prefetches adjacent pages, aborts obsolete requests, and evicts distant pages.
Only the current page is rendered. It never uses localStorage for private lists.
Storefront pagination uses Vue; CRM uses the same cache with its existing JS.
Cart contents, order lines, banner previews, and form choices remain complete
within their parent view; they are not independent paginated browsing lists.

Visible tabs check for updates every 30 seconds and on focus/reconnection. An
animated Persian notice offers a fresh snapshot; accepting returns to page one.
Failed requests preserve the current snapshot and expose retry controls. Snapshot
rows and page counts survive edits, additions, and deletions for seven days.
Expired snapshots return HTTP 410 and request explicit refresh. Private snapshots
require the same account, and every CRM page request rechecks active staff access.
Checkout always validates current stock and prices independently of snapshots.

Model save/delete signals maintain revision counters; audited order transitions
also invalidate through their history records. Future import jobs using
`bulk_create`, `bulk_update`, raw SQL, or `QuerySet.update` must explicitly call
`shop.list_signals.bump` for affected scope keys, because Django bypasses model
signals for these operations. Normal storefront, CRM, and admin writes are covered.

Run this maintenance command daily in production to bound snapshot disk usage:

```powershell
python manage.py prune_list_snapshots
```

Pagination verification:

```powershell
python manage.py test shop
node --test shop/frontend.test.cjs shop/pagination.test.cjs
# Optional, with isolated Chrome debugging on 9223:
node shop/browser-pagination-smoke.cjs http://127.0.0.1:8000
node shop/browser-commerce-smoke.cjs http://127.0.0.1:8000
```
