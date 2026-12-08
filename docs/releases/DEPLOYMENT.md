# Oyna 2.0 deployment runbook

The production configuration uses a separate Compose project, PostgreSQL volume, Django settings module and TLS proxy. The release audit exercised it over loopback. The development stack remains at http://localhost:8080. The latest image inventory, advisory dispositions, test evidence and deployment recommendation are in the [security release gate](../reports/SECURITY_RELEASE_REPORT.md).

## Configure a staging or production host

1. Install a supported Docker Engine and Compose on the target host through its normal operations process. Keep the project configuration and deployment env file under restricted access.
2. Copy `deployment/production.env.example` to a new file outside the source tree with mode `0600`. Set different administrator and application PostgreSQL passwords and a Django key of at least 50 characters, generated with a cryptographically secure random generator. Use distinct credentials, project names and PostgreSQL volumes for each environment.
3. Set `DJANGO_ALLOWED_HOSTS` to exact hostnames and `DJANGO_CSRF_TRUSTED_ORIGINS` to comma-separated HTTPS origins with the port where applicable. Hostnames contain no schemes or ports. List the actual browser origins without paths or trailing slashes. Point `OYNA_TLS_CERT` to the full chain and `OYNA_TLS_KEY` to the protected key. Keep both outside the checkout.
4. The HTTPS port defaults to loopback `8443`. Route the external HTTPS endpoint to this TLS proxy through an approved load balancer or set an explicit bind address and port. Close unrelated ports and ensure direct access to Django and PostgreSQL is blocked. Serve HTTP redirects at the external ingress using the configured canonical HTTPS hostname. Forward the original trusted Host when using a load balancer. If the ingress masks client addresses, configure Nginx's real-IP module only for explicitly trusted ingress networks before relying on per-IP controls.
5. Leave both demo flags at `0` for production. Automatic demo seeding and development-mode cookies are disabled in the production settings regardless of local dev flags. Provision the first administrator through an approved management session with a unique credential. Use the release's approved city and sport lookup data before onboarding venue owners. Validate permissions and the empty catalog before opening access.

Set `OYNA_PROD_ENV` to the absolute location of the protected production env file, then run the following from the source directory.

```bash
prod() { docker compose --env-file "$OYNA_PROD_ENV" -p oyna-production -f compose.production.yaml "$@"; }
prod config --quiet
prod up --build -d --wait
prod ps
prod exec -T backend python manage.py migrate --check
prod exec -T backend python manage.py bootstrap_taxonomies
prod exec -T backend python manage.py check --deploy
prod logs --tail=30 backend match-worker frontend
```

The application role owns its database and runs migrations without PostgreSQL superuser, role-creation or database-creation privileges. Keep administrator credentials on the database service. The web process applies migrations before receiving traffic. The production PostgreSQL pin uses Alpine for new deployments and starts directly as the PostgreSQL user. Transfer an existing Debian PostgreSQL database through a verified logical dump and restore into a new volume. Keep the original database until verification and cutover are complete. Back up data and verify restore on isolated infrastructure before any future schema or image upgrade. Ingress serves one year of HSTS for the application origin. Django's `W005` and `W021` are expected with the current subdomain and preload policy. Decide those policies with the domain operator before enabling either. The edge adds a same-origin CSP, denies framing and constrains request size to 32 KiB. The styles attribute exception supports dynamic chart dimensions. Same-origin sessions and CSRF cookies are Secure. Nginx overwrites the scheme and client address and strips forwarded host and address inputs. Read the framework and proxy guidance when configuring a different ingress. [Django deployment checks](https://docs.djangoproject.com/en/5.2/ref/checks/#security) · [Nginx proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html)

## Isolated public academic demonstration

Use the production Compose file for the demonstration. The Bookworm database image in the localhost development profile has separate unresolved scanner findings. The demonstration requires a distinct hostname, isolated Compose project and database, independent credentials, synthetic records only and an ingress access gate. Use a dedicated VM or equivalent isolated host boundary. Keep the demo network and backups separate from live services. Expose only HTTPS through the approved gate and keep the Compose listener on loopback when the gate runs on the same host. Verify the host's patch status and deny direct access to container and database ports before opening the event.

Keep Admin access disabled on the public demo. The demo application rejects Admin credentials, ignores existing Admin sessions and disables public registration. To demonstrate moderation, use a private operator environment with separately provisioned staff credentials and protected ingress. Obtain a fresh TLS certificate and verify it on the actual domain. Limit visitor access to individual Player accounts. Reserve owner credentials for presenters and rotate the seed owner password before sharing any account. Withdraw demo access and preserve only the agreed synthetic evidence when the event ends.

Create a protected file from `deployment/production.env.example`, set both `OYNA_ISOLATED_DEMO=1` and `OYNA_MOCK_PAYMENTS=1`, and point `OYNA_DEMO_ENV` to that file. Both flags are required for mock settlement. The mock events have no connection to an external payment provider and collect no card details. The deployed service keeps DEBUG, development cookies and automatic seeding disabled.

The following fixture setup runs before ingress access is opened, on a new demo project with synthetic data only. Export `OYNA_DEMO_PASSWORD` securely with a fresh value used only for the seed operation. The one-off container applies development settings only to the fixture process. It leaves the running service on protected settings.

```bash
demo() { docker compose --env-file "$OYNA_DEMO_ENV" -p oyna-academic-demo -f compose.production.yaml "$@"; }
demo config --quiet
demo up --build -d --wait
demo run --rm --no-deps \
  -e DJANGO_SETTINGS_MODULE=config.settings \
  -e OYNA_DEV_MODE=1 -e OYNA_DEV_SEED=1 -e OYNA_MOCK_PAYMENTS=1 \
  -e OYNA_DEMO_PASSWORD backend sh -ec 'python manage.py seed_demo && python manage.py seed_schedules && python manage.py seed_sprint6'
unset OYNA_DEMO_PASSWORD
demo exec backend python manage.py changepassword owner@demo.example.test
demo exec -T backend python manage.py shell -c 'from apps.accounts.models import Role, User; User.objects.filter(role=Role.ADMIN).update(is_active=False)'
```

Issue distinct visitor credentials. Verify anonymous and Player access to Admin are denied, the intended demo payments remain simulated, and visitor requests cannot enter management or database networks. An HTTPS proxy is the only published service. The proxy, Django and database are on separate network segments, and Django and the worker have no external network route. The demonstration has an access deadline and an operator who can close ingress if abuse or instability occurs.

## Back up and verify recovery

Create encrypted off-host copies under the applicable retention policy. A logical dump contains customer and booking data. Restrict permissions, keep it out of the repository and source package, and transfer it only through the approved backup channel.

```bash
umask 077
dump=$(mktemp /secure/backups/oyna-XXXXXX.dump)
prod exec -T db sh -ec 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$dump"
prod exec -T db pg_restore --list < "$dump" > "$dump.toc"
```

Rehearse restores inside a separate Compose project. Use a fresh database name. The command fails if that name already exists. Verify counts and business constraints, point a separate application instance at the restored database and perform an authenticated smoke test before any operational cutover.

```bash
restore() { docker compose --env-file "$OYNA_RESTORE_ENV" -p oyna-restore -f compose.production.yaml "$@"; }
restore up --build -d --wait db
restore exec -T db sh -ec 'createdb -U "$POSTGRES_USER" -O "$POSTGRES_APP_USER" oyna_restore_check'
restore exec -T db sh -ec 'pg_restore --exit-on-error --no-owner --role="$POSTGRES_APP_USER" -U "$POSTGRES_USER" -d oyna_restore_check' < "$dump"
restore exec -T db sh -ec 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d oyna_restore_check -c "SELECT count(*) FROM django_migrations"'
```

The release audit verified local PostgreSQL backup inventory and a restore into a new isolated database. A real recovery exercise should record elapsed time, recovery point, recovered counts and access controls.

## Operations

- Monitor all four Compose health checks, API and worker availability, 429/5xx rates and job expiry delays. The worker refreshes a heartbeat after a successful pass. A Docker health status surfaces failures. Container restart policies recover an exited process, while an unhealthy but running process requires operator investigation.
- Forward bounded stdout/stderr logs to the chosen operational sink. Limit retention and access. Access logs omit query strings, credentials and cookies. Redact and scope logs before sharing.
- Recheck dependency and container advisories on the exact built artifacts with current advisory data. Review database privileges and retest backup and restore on the chosen infrastructure. Dependency manifests include a separate build-only lock for Psycopg, which is linked to Alpine system libpq. The compiled backend runs exclusively against PostgreSQL.
- GitHub Actions workflow `.github/workflows/qa.yml` runs migrations, PostgreSQL and Chromium suites, backend and frontend lint, translation coverage, type checks and production build. Confirm its first hosted run when repository publication is authorized.

## Source handoff

```bash
python scripts/package-source.py /tmp/oyna-source.tar.gz
tar -tzf /tmp/oyna-source.tar.gz
```

The output path must be new and outside the source tree. The package includes `.env.example`, reviewed production placeholders, code and documentation. It excludes local env files, symlinks, database dumps and generated dependency, build and test caches. Check the listing and perform the project's secret scan before distributing the archive. Keep existing database backups separate.
