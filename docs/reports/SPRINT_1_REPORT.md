# Oyna 2.0 | Sprint 1 report

**US-01 and US-02 · 8 planned story points · Local verification on 1 December 2026**

## 1. Completed functionality

| Story | Delivered |
| --- | --- |
| US-01 · 5 SP | Player and Owner registration, separate sign-in, session restoration, sign-out and a private account page. New Owner accounts show pending verification. Admin accounts are provisioned through a trusted CLI procedure or the development seed. The backend enforces account roles and guards privileged fields. |
| US-02 · 3 SP | Public homepage and paginated catalog backed by PostgreSQL. Cards show sport, city, fictional address, hourly price in KZT, pitch artwork and a sample label. The API serves 20 deterministic fixtures and excludes facilities or owners that fail publication rules. |

The React UI preserves the Premium Hybrid wordmark, pitch illustrations, Manrope typography, forest and lime palette, and responsive venue cards. Homepage, catalog, registration, sign-in and role-aware account pages support light and dark themes. The catalog handles loading, empty results and retryable errors. Auth forms show server validation and request progress, with accessible labels and focus states.

## 2. Architecture and implementation decisions

- Nginx serves the Vite build and forwards `/api/` to Gunicorn and Django REST Framework on the same origin. Compose publishes only the frontend on loopback. PostgreSQL uses a named volume and stays on the internal network.
- Django uses a custom UUID user model, normalized email and a case-insensitive uniqueness constraint. Registration rejects admin roles, staff flags and owner verification fields. Passwords are hashed with Django defaults and validated with a 12-character minimum. Login rotates the CSRF token. Cookies are HTTP-only and SameSite=Lax, with the Secure flag enabled outside the local development profile.
- Django stores sessions in PostgreSQL. Unsafe auth requests use CSRF protection even before authentication. Auth attempts are limited through atomic PostgreSQL counters shared across workers. Login has a per-address and per-account limit. Sign-out invalidates the server session and clears the UI's in-memory account data. Browser storage holds only the theme preference.
- Public catalog eligibility is enforced in the queryset. A facility must be active, approved and associated with a sport, with an active approved Owner. Responses expose only the public summary. Seed reruns preserve existing passwords and fixture edits.
- The UI prototype includes future workflows. The Sprint 1 UI uses the signed-in account from the API for navigation, and supports venue summaries and pagination. Filters, details, approval queues and scheduling follow the Sprint 2 contract. The handbook's original planning material remains available for team review.
- Python 3.14.10, Node 24.16.0, PostgreSQL 17.10 and Nginx 1.30.0 container bases are pinned by tag and digest. Application dependencies are pinned via `backend/requirements.lock` and `frontend/package-lock.json`. The host frontend lint, build and browser runs used Node 26.13.1. Django 5.2 LTS supports this Python runtime. [Django 5.2 release notes](https://docs.djangoproject.com/en/5.2/releases/5.2/)

## 3. Changed files

| Path | Purpose |
| --- | --- |
| `.env.example`, `.gitignore`, `scripts/init-local-env.py` | Environment template, generated local credentials and source exclusions |
| `compose.yaml`, `compose.qa.yaml` | Persistent localhost stack and isolated browser QA stack |
| `backend/config/`, `backend/manage.py`, `backend/entrypoint.sh`, `backend/Dockerfile`, `backend/.dockerignore` | Django settings, API routing and error responses, migrations at startup and backend runtime |
| `backend/apps/accounts/` | User model, auth endpoints, permissions, request throttling, migrations and tests |
| `backend/apps/facilities/` | Catalog model, API, initial migration, seed command and tests |
| `backend/requirements.in`, `backend/requirements.lock`, `backend/pyproject.toml` | Locked dependencies and Ruff configuration |
| `frontend/src/`, `frontend/index.html`, `frontend/public/` | React pages, API client, styles, artwork and Manrope license |
| `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/eslint.config.js` | Toolchain, production build and lint configuration |
| `frontend/Dockerfile`, `frontend/.dockerignore`, `frontend/nginx.conf` | Frontend container and same-origin reverse proxy |
| `frontend/playwright.config.ts`, `frontend/tests/sprint-1.spec.ts` | Integrated browser and accessibility tests |
| `README.md`, `SPRINT_1_REPORT.md`, `docs/sprint-1/` | Startup guide, handoff and rendered screenshot evidence |

## 4. Actual test results

| Check | Observed outcome |
| --- | --- |
| A01 · US-01 | PASS. Registration persisted one normalized Player with a hashed password. Separate login established the session. |
| A02 · US-01 | PASS. A case-variant duplicate returned HTTP 409. Two concurrent PostgreSQL requests yielded one HTTP 201 and one HTTP 409, with one stored account. |
| A03 · US-01 | PASS. Public Admin signup and privileged fields returned HTTP 400. PostgreSQL rejected an inconsistent staff flag and an Owner without verification state. |
| A04 · US-02 | PASS. The API returned 20 labeled sample facilities and omitted inactive, unapproved, sportless and ineligible-owner listings. |
| A05 · US-02 | PASS. With no eligible facilities, the API returned a zero-count page. The UI rendered its empty state. |
| Django tests | 19/19 passed against PostgreSQL in 5.014 s. Also covered application and database health, anonymous and cross-origin CSRF rejection, login throttling, logout, pagination and deterministic seeding. |
| Playwright | 8/8 passed in Chromium against the isolated Compose stack in 11.9 s. Covered live registration and sign-in, Player/Owner/Admin account views, sign-out and refreshed sessions, 20 rendered photos and labels, catalog recovery states, responsive layout and keyboard navigation. Browser interception was used to reproduce loading, network failure and empty responses. |
| Accessibility | The exercised light and dark pages returned zero axe violations for the tested WCAG 2.1 AA tags. Keyboard skip navigation worked. The homepage had no horizontal overflow at 390, 768, 1024 and 1440 px. |
| Build, lint and migrations | Ruff lint and format check, ESLint, TypeScript, Vite production build, Django system check and migration drift check passed. Compose built both application images and reported all three services healthy. |
| Live localhost smoke | All five UI URLs loaded. Health returned HTTP 200, all 20 fixtures were labeled, and login, current-account lookup and logout worked for each demo role. |
| PostgreSQL backup and restore | A QA archive restored into a new PostgreSQL database with 20 sample facilities present. |

Captured and inspected the real app in Chromium. [Desktop home](../sprint-1/home-1440.png) · [Mobile home](../sprint-1/home-390.png) · [Tablet](../sprint-1/home-768.png) · [1024 px](../sprint-1/home-1024.png) · [Light catalog](../sprint-1/catalog-light.png) · [Dark catalog](../sprint-1/catalog-dark.png) · [Dark sign-in](../sprint-1/login-dark.png) · [Desktop registration](../sprint-1/register-desktop.png) · [Mobile registration](../sprint-1/register-mobile.png) · [Owner account](../sprint-1/owner-desktop.png)

## 5. Remaining issues

- Formal team review and sprint acceptance are pending. Jira setup is postponed. Automated checks and screenshots cover Chromium, with a targeted keyboard check and axe scans. Other browser engines and manual screen reader testing were outside this verification run.
- The runtime is a local HTTP demonstration. A future externally hosted environment requires HTTPS and a separate environment configuration with demo seeding disabled.
- The sample art and addresses are fictional. Venue filters, richer venue descriptions, schedules and approval workflows are Sprint 2 work.

## 6. Exact startup and verification commands

From the repository root:

```bash
python scripts/init-local-env.py
docker compose up --build -d --wait
docker compose ps
curl -fsS http://localhost:8080/api/v1/health/
```

Startup applies migrations and seeds in development. The initialization script preserves an existing `.env`. A seed rerun is available with `docker compose exec -T backend python manage.py seed_demo`. For a trusted Admin account, run `docker compose exec backend python manage.py createsuperuser` and supply the credentials interactively.

Run the backend checks and PostgreSQL tests:

```bash
docker compose exec -T backend python manage.py check
docker compose exec -T backend python manage.py makemigrations --check --dry-run
docker compose exec -T backend python manage.py test --verbosity 2
```

To reproduce browser verification with a separate temporary PostgreSQL database:

```bash
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml up --build -d --wait
(
  cd frontend
  npm ci
  npm run lint
  npm run build
  export PLAYWRIGHT_BROWSERS_PATH=/tmp/oyna-playwright
  npx playwright install chromium
  OYNA_DEMO_PASSWORD="$(sed -n 's/^OYNA_DEMO_PASSWORD=//p' ../.env)" OYNA_QA_SCREENSHOTS=1 npm test
)
docker compose -p oyna-qa -f compose.yaml -f compose.qa.yaml stop
```

To lint and check Python formatting with the verified dev-tool pin:

```bash
python -m venv backend/.venv
backend/.venv/bin/pip install ruff==0.17.6
backend/.venv/bin/ruff check backend scripts
backend/.venv/bin/ruff format --check backend scripts
```

Back up the local database and optionally restore into a fresh database called `oyna_restore`. The application keeps using its original database.

```bash
umask 077
docker compose exec -T db sh -ec 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > /tmp/oyna-local.dump
docker compose exec -T db sh -ec 'createdb -U "$POSTGRES_USER" oyna_restore'
docker compose exec -T db sh -ec 'pg_restore --exit-on-error --no-owner -U "$POSTGRES_USER" -d oyna_restore' < /tmp/oyna-local.dump
```

## 7. Local application URLs

| Page | URL |
| --- | --- |
| Homepage | [http://localhost:8080/](http://localhost:8080/) |
| Catalog | [http://localhost:8080/facilities](http://localhost:8080/facilities) |
| Registration | [http://localhost:8080/register](http://localhost:8080/register) |
| Sign in | [http://localhost:8080/login](http://localhost:8080/login) |
| Account | [http://localhost:8080/profile](http://localhost:8080/profile) |
| API catalog | [http://localhost:8080/api/v1/facilities/](http://localhost:8080/api/v1/facilities/) |
| API and database health | [http://localhost:8080/api/v1/health/](http://localhost:8080/api/v1/health/) |

## 8. Demonstration accounts

| Role | Email | Verification |
| --- | --- | --- |
| Player | `player@demo.example.test` | Player |
| Owner | `owner@demo.example.test` | Approved |
| Admin | `admin@demo.example.test` | Development Admin |

All three use the password generated for the first seed. Retrieve it on the local machine from the repository root:

```bash
sed -n 's/^OYNA_DEMO_PASSWORD=//p' .env
```

The actual password lives in the ignored `.env`. It stays the same in the seeded accounts if the environment value is later edited. To demonstrate a pending Owner, register a new fictional account using the Venue owner option, then sign in.

## 9. Sprint 2 prerequisites

- Review the Sprint 1 increment with the team and record the actual acceptance decision. Confirm Sprint 2 selection, capacity and approval rules for US-04, US-03, US-09 and US-05.
- Keep the Sprint 1 public visibility and normalized-account rules as regression checks. Confirm how changes to published venue details trigger reapproval and which photos are authorized for use.
- Agree on the owner/admin approval and ownership matrix, Almaty date handling and slot/claim migration dependencies. Lift the matching tests from the QA plan into the Sprint 2 acceptance set.
