# UniMarket - Campus Second-Hand Marketplace

## 1. Project Overview

UniMarket helps university students buy and sell second-hand items such as textbooks, electronics, and furniture. It provides university email verification, searchable listings, saved items, real-time chat and offers, Stripe payments, order tracking, and report moderation.

The application uses React and TypeScript for the frontend, Django for the backend, PostgreSQL for data storage, and Redis with Celery and Channels for background tasks and real-time updates.

## 2. Dependencies and Versions

Runtime: Python 3.12, Node.js 22, PostgreSQL 16, Redis 7, and Docker Compose v2. Nginx uses the unpinned `nginx:alpine` image.

### Frontend Dependencies

Versions below come from [package-lock.json](frontend/package-lock.json) and include runtime and development dependencies.

| Dependency | Version |
| --- | --- |
| `@stripe/react-stripe-js` | 6.12.0 |
| `@stripe/stripe-js` | 9.17.0 |
| `@types/qrcode` | 1.5.6 |
| `lucide-react` | 1.47.0 |
| `qrcode` | 1.5.4 |
| `react` | 19.3.0 |
| `react-dom` | 19.3.0 |
| `react-router-dom` | 7.18.4 |
| `@eslint/js` | 10.0.1 |
| `@tailwindcss/vite` | 4.3.3 |
| `@types/node` | 24.13.4 |
| `@types/react` | 19.3.0 |
| `@types/react-dom` | 19.3.0 |
| `@vitejs/plugin-react` | 6.1.1 |
| `eslint` | 10.10.0 |
| `eslint-config-prettier` | 10.1.8 |
| `eslint-plugin-prettier` | 5.5.6 |
| `eslint-plugin-react-hooks` | 7.1.1 |
| `eslint-plugin-react-refresh` | 0.5.7 |
| `globals` | 17.12.0 |
| `prettier` | 3.9.8 |
| `tailwindcss` | 4.3.3 |
| `typescript` | 6.0.3 |
| `typescript-eslint` | 8.70.0 |
| `vite` | 8.3.0 |

### Backend Dependencies

These are recorded local versions; Celery shows the repository version range. Only Stripe is pinned to an exact version, so installations may differ. Complete entries marked `To confirm` before submission.

| Dependency | Version / range |
| --- | --- |
| `Django` | 6.1.2 |
| `psycopg[binary]` | 3.3.6 |
| `django-environ` | 0.14.0 |
| `djangorestframework` | 3.18.3 |
| `django-cors-headers` | 4.9.0 |
| `Pillow` | 12.3.0 |
| `redis` | 8.1.0 |
| `celery[redis]` | >=5.6,<6 |
| `boto3` | 1.43.108 |
| `stripe` | 15.6.1 |
| `channels` | 4.3.2 |
| `channels-redis` | 4.3.0 |
| `daphne` | 4.2.3 |
| `gunicorn` | To confirm |
| `pyotp` | To confirm |
| `coverage` | To confirm |

## 3. Installation Instructions

Install **Git and Docker with Docker Compose v2**. Docker installs the application dependencies, PostgreSQL, and Redis; no separate host installation is required. Start Docker before continuing. Run all commands from the repository root.

```sh
git clone https://github.sydney.edu.au/2026S2-INTERNET-SOFTWARE-PLATFORM/Thu-13-16-04.git
cd Thu-13-16-04
git switch main
```

Repository access requires an authorised university GitHub account.

Create the configuration files if they do not already exist:

```sh
# macOS/Linux
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

On Windows PowerShell, use `Copy-Item` instead of `cp`. Replace the example placeholders using the settings below.

## 4. Configuration and Environment Setup

### Root `.env`

This file configures the database and published host ports. Replace the password:

```dotenv
DB_NAME=unimarket
DB_USER=unimarket
DB_PASSWORD=replace-with-your-local-password
DB_PORT=5432
HTTP_PORT=8080
HTTPS_PORT=8443
```

### `backend/.env`

Replace the example file contents with this local configuration, using the same database password as above:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1,[::1]
FRONTEND_URLS=http://localhost:8080
CSRF_TRUSTED_ORIGINS=http://localhost:8080
CORS_ALLOWED_ORIGINS=http://localhost:8080
SESSION_COOKIE_SECURE=false
CSRF_COOKIE_SECURE=false
DB_NAME=unimarket
DB_USER=unimarket
DB_PASSWORD=replace-with-your-local-password
DB_HOST=db
DB_PORT=5432
REDIS_URL=redis://redis:6379/1
CELERY_BROKER_URL=redis://redis:6379/2
CHANNEL_REDIS_URL=redis://redis:6379/3
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

Generate a value for `SECRET_KEY` and paste the output into the file:

```sh
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(50))"
```

| Settings | Purpose |
| --- | --- |
| `SECRET_KEY`, `DEBUG` | Django signing secret and local debug mode |
| `ALLOWED_HOSTS`, frontend/origin settings | Allowed hosts, redirects, and browser request origins |
| `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` | Allow local HTTP cookies when set to `false` |
| `DB_*` | PostgreSQL connection and credentials |
| Redis URLs | Cache, background task broker, and real-time messaging |
| `EMAIL_BACKEND` | Prints verification emails to backend logs for local testing |

### `frontend/.env`

Use the shared Nginx entry point for API and WebSocket requests:

```dotenv
VITE_API_TARGET=http://localhost:8080
```

Do not leave this value empty or append `/api`. If changing the HTTP port, also update this URL and the backend origin settings. Keep real credentials out of Git and frontend `VITE_*` variables.

### External Services

**Email:** The configuration above prints verification codes to `docker compose --profile dev logs -f backend`. Register with a university email ending in `.edu` or `.edu.xx`. For real email delivery, configure an SMTP backend and the `EMAIL_*` settings in [backend/.env.example](backend/.env.example); no mail server is included.

**Images:** Uploading listing or chat images requires S3. Add the following to `backend/.env`:

```dotenv
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_S3_REGION_NAME=your-bucket-region
AWS_STORAGE_BUCKET_NAME=your-bucket-name
```

Allow uploads and deletes through the service credentials, configure bucket CORS for the frontend origin and `PUT` requests, and provide appropriate read access for image display. Omit `AWS_S3_ENDPOINT_URL` for standard AWS S3.

**Payments:** Add Stripe test credentials to `backend/.env`:

```dotenv
STRIPE_SECRET_KEY=sk_test_your-test-key
STRIPE_WEBHOOK_SECRET=whsec_your-listener-secret
```

For local payment testing, install Stripe CLI and run in another terminal:

```sh
stripe login
stripe listen --events checkout.session.completed --forward-to http://localhost:8080/api/payments/webhook/
```

Use the same Stripe account/sandbox as the backend key. Copy the listener's signing secret into `STRIPE_WEBHOOK_SECRET`. After the application is running, recreate the backend to load it:

```sh
docker compose --profile dev up -d --no-deps --force-recreate backend
```

## 5. Run and Use the Application

Build and start the development stack:

```sh
docker compose --profile dev up --build -d
docker compose --profile dev ps -a
```

Docker installs frontend dependencies using `npm ci` and backend dependencies from [requirements.txt](backend/requirements.txt). PostgreSQL creates the configured database on first startup, and the `migrate` service applies schema migrations automatically. Its `Exited (0)` status indicates success; no manual SQL import is needed.

Create sample listings and an administrator:

```sh
docker compose --profile dev exec backend python manage.py seed_demo
docker compose --profile dev exec backend python manage.py createsuperuser
```

Open **http://localhost:8080**. Demo users `seller1`, `mia.okafor`, `liang.zhang`, and `arjun.patel` are created with password `Market!2026`; existing passwords are unchanged. These accounts are for local demonstration only.

| Page | Path |
| --- | --- |
| Browse or publish listings | `/products`, `/products/new` |
| Register or log in | `/register`, `/login` |
| Chat and orders | `/messages`, `/orders` |
| Profile and balance | `/profile`, `/balance` |
| Administration | `/admin` (use the created superuser) |

Use separate browser sessions for buyer and seller accounts. Browse a listing, contact its seller, reserve it, and proceed to checkout. With the Stripe listener running, test payment using card `4242 4242 4242 4242`, a future expiry, and any three-digit CVC. Payment is confirmed by a signed webhook, not by the return-page redirect.

Useful commands:

```sh
# View logs
docker compose --profile dev logs -f backend celery

# Reload changed backend environment variables
docker compose --profile dev up -d --force-recreate backend celery

# Stop containers while retaining database volumes
docker compose --profile dev down
```

Do not add `--volumes` when stopping unless you intend to delete stored data. Changing the database password in `.env` does not update an existing database user's password.

## 6. Checks and Known Issues

With the development stack running:

```sh
docker compose --profile dev exec backend python manage.py check
docker compose --profile dev run --rm backend python manage.py test --noinput
docker compose --profile dev run --rm --no-deps frontend npm run lint
docker compose --profile dev run --rm --no-deps frontend npm run build
```

- Most backend dependencies are unpinned. Before submission, record the missing exact versions using `docker compose --profile dev exec backend python -m pip freeze`.
- Image uploads and payments require valid S3 and Stripe settings. For pending payments, check the listener, signing secret, and webhook logs.
- Access the application through port `8080`; backend port `8000` and Vite port `5173` are internal to Compose.
- HTTPS is not configured. The `prod` profile also enables backend debugging and needs further configuration before public deployment.

See [backend/README.md](backend/README.md) for detailed payment and order behaviour. Keep this README on the repository's **main branch** for assessment.

Container startup and tests were not executed in the documentation environment because Docker was unavailable.
