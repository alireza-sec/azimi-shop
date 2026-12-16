# Deploy azimi-shop.ir

This deployment uses a single Linux host with Docker Engine, Docker Compose v2,
and public TCP ports 80 and 443 available to Caddy. Caddy issues and renews the
TLS certificate and redirects HTTP to HTTPS. Gunicorn and PostgreSQL are
reachable only on the Docker networks used by this stack.

## First release

1. Point the DNS `A` record for `azimi-shop.ir` at the host's public IPv4
   address. Publish an `AAAA` record only if the host also accepts traffic on
   that IPv6 address. Allow inbound TCP ports 80 and 443 in the cloud firewall.
   This Compose file binds those ports directly. For a provider-managed
   ingress that owns those ports, configure its host routing and TLS before
   publishing the app through that ingress.
2. Check out the release on the host. From the repository directory, prepare
   the environment file:

   ```sh
   (umask 077; test ! -e .env.production && cp .env.production.example .env.production)
   chmod 600 .env.production
   ```

   Generate three independent values with `openssl rand -hex 32`. Put one in
   each of `DJANGO_SECRET_KEY`, `POSTGRES_ADMIN_PASSWORD`, and
   `POSTGRES_PASSWORD` in `.env.production`. Store a copy in your secret
   manager. Keep `SHOP_DOMAIN=azimi-shop.ir` for this release.
3. Use this Compose command from the repository directory:

   ```sh
   shop_compose() {
     docker compose --env-file .env.production -f compose.production.yaml "$@"
   }
   shop_compose config --quiet
   shop_compose up --build -d --wait --wait-timeout 180
   shop_compose exec web python manage.py check --deploy
   shop_compose exec web python manage.py createsuperuser
   curl -fsS https://azimi-shop.ir/healthz/
   ```

   Omit `createsuperuser` if you are importing an existing administrator.
   Django runs schema migrations before Gunicorn starts. If HTTPS fails, check
   DNS and port reachability, then inspect `shop_compose logs --tail=100 caddy`.
   Django reports W005 and W021 because HSTS applies to this hostname only,
   with browser preload disabled.
4. Open the storefront at `https://azimi-shop.ir/` and verify sign-in, cart,
   and order placement with a test account. Open `/crm/` or `/admin/` to
   configure products, inventory, and delivery methods. Production temporarily
   blocks sign-in from an IP address after 10 failed attempts within 15 minutes.
   If your hosting provider puts another proxy in front of Caddy, verify how
   Caddy identifies client IP addresses before inviting customers.

PostgreSQL 17 stores data in `postgres_data`. The app connects as the
non-superuser `azimi_shop`. Caddy stores certificates in `caddy_data` and
`caddy_config`. Keep the same Compose project when deploying updates so those
volumes are reused. `docker compose down -v` deletes the volumes. PostgreSQL
initializes its passwords on the first start. To rotate a password later, update
the role inside PostgreSQL and the corresponding value in `.env.production`
before recreating the affected services.

## Updates and maintenance

Back up the database before deploying a new revision. Then check out the new
revision and run:

```sh
shop_compose up --build -d --wait --wait-timeout 180
shop_compose exec web python manage.py check --deploy
curl -fsS https://azimi-shop.ir/healthz/
```

Schedule `shop_compose exec -T web python manage.py prune_list_snapshots` daily
on the host. Use the full Compose command in your scheduler with paths to the
repository and the env file. Checkout records an unpaid order for the shop to
confirm. The payment gateway and SMS sign-in are placeholders.

## PostgreSQL backup and restore

Run the following from the repository directory with `shop_compose` defined as
above. Automate the backup and store an encrypted copy off the host.

```sh
umask 077
mkdir -p backups
backup="backups/azimi-shop-$(date -u +%Y%m%dT%H%M%SZ).dump"
shop_compose exec -T db pg_dump -w -U azimi_shop -d azimi_shop -Fc > "$backup.part" &&
  mv "$backup.part" "$backup"
```

To check a backup, restore it into a fresh recovery database and review the
data there:

```sh
shop_compose exec -T db createdb -w -U postgres -O azimi_shop azimi_shop_restore
shop_compose exec -T db pg_restore -w -U azimi_shop -d azimi_shop_restore \
  --single-transaction --exit-on-error < "$backup"
shop_compose exec -T db psql -w -U azimi_shop -d azimi_shop_restore \
  -c 'SELECT count(*) FROM shop_order;'
```

For a recovery cutover, stop writes, verify the restored data and schema
against the release you are running, and keep the original database until the
recovery is confirmed.

## Existing SQLite data

The production stack starts with a fresh PostgreSQL database. If you have data
to carry over, rehearse the import with a copy and keep the original SQLite
database as a backup. Stop writes to the SQLite store before taking the final
export. With the project's Python environment activated, export from the
SQLite checkout using the same application revision:

```sh
umask 077
mkdir -p backups
DJANGO_DB_ENGINE=sqlite DJANGO_DB_PATH=/path/to/db.sqlite3 \
  python manage.py dumpdata --natural-foreign \
  --exclude contenttypes --exclude auth.permission --exclude sessions \
  --exclude shop.listsnapshot --exclude shop.listsnapshotpage \
  > backups/azimi-shop-import.json
```

Transfer the fixture securely to the production host. Start the database and
web services to run migrations, import the fixture, and then start Caddy:

```sh
shop_compose up --build -d --wait --wait-timeout 180 db web
shop_compose exec -T web python manage.py loaddata --format=json - < backups/azimi-shop-import.json
shop_compose up -d --wait --wait-timeout 180
```

Compare product, user, and order counts, check stock and order history, and
confirm an existing staff login. Users sign in again because sessions are
excluded. The fixture contains customer data and password hashes, so protect
it like a database backup.
