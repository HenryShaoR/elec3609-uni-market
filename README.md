# UniMarket - Campus Second-Hand Marketplace

## 1. Project Overview

UniMarket helps university students buy and sell second-hand items such as textbooks, electronics, and furniture. It provides university email verification, searchable listings, saved items, real-time chat and offers, Stripe payments, order tracking, and report moderation.

The application uses React and TypeScript for the frontend, Django for the backend, PostgreSQL for data storage, and Redis with Celery and Channels for background tasks and real-time updates.

## 2. Installation Instructions

### 2.1. Prerequisites

1. `git`

    Git is needed to clone the repository to the local environment. It must have setup the github account to have access to the repository.

    Select your OS in [Installation Guide](https://git-scm.com/install/) and follow the instructions to install git.

2. `docker`

    Docker is needed to run the application in a containerized environment. 

    Follow the Installation Guide: 
    - [MacOS](https://docs.docker.com/desktop/setup/install/mac-install/)
    - [Windows](https://docs.docker.com/desktop/setup/install/windows-install/)
    - [Linux](https://docs.docker.com/desktop/setup/install/linux/)

3. `stripe`

    Stripe is needed to process payments.

    Follow the [installation guide](https://docs.stripe.com/cli/install) to install Stripe CLI.

    [Create/login your Stripe account](https://dashboard.stripe.com/login), create a new project sandbox, and note down the **secret key** and **publishable key** in [Stripe Dashboard](https://dashboard.stripe.com/). You can find your account ID (`acct_...`) in the url: https://dashboard.stripe.com/settings/account. 

    Enable **Stripe Connect** in https://dashboard.stripe.com/\<account ID\>/test/connect, click on **Get Started**, select **Marketplace**. and save.

    Enable **Account V1 Support** in https://dashboard.stripe.com/\<account ID\>/test/settings/developers/api-policies.

4. `AWS S3`

    The system requires an AWS account and an S3 bucket to store binary files such as product images (or an equivalent S3-compatible bucket such as Cloudflare R2).

    - `AWS`
        1. Create a bucket in [AWS Console](https://ap-southeast-2.console.aws.amazon.com/s3/home?region=ap-southeast-2#). Note down the **bucket name** and **region**.
        2. In [IAM Users](https://us-east-1.console.aws.amazon.com/iam/home?region=ap-southeast-2#/users), select your user and navigate to **Security Credentials** and generate an **Access keys**. Note down the **access key** and **secret access key**.
    - `Cloudflare`
        1. Create a bucket in [Cloudflare Dashboard](https://dash.cloudflare.com/). Select `Storage & databases/R2 Object Storage` and click **Create a bucket**. Note down the bucket name.
        2. Click on **Manage API Tokens** at the bottom-right corner and select **Create Account API Token**.
        3. Select **Admin Read and Write**, **TTL**: `forever`, **Create Account API Token**.
        4. Note down the **Access Key ID**, **Secret Access Key**, and the url below. 

5. Mail service
    During development, Gmail was selected to send emails. 
    1. Enable 2-Step Verification in your Gmail account.
    2. Generate an App Password in [App Passwords](https://myaccount.google.com/apppasswords). Note down the 16-character app password.

### 2.2. Installation

Everything will be executed in docker containers. Thus, no manual installation in the host machine is needed. The project is intended to run in Linux/Unix-like environment and is verified on Ubuntu, MacOS, and WSL.

```sh
git clone https://github.sydney.edu.au/2026S2-INTERNET-SOFTWARE-PLATFORM/Thu-13-16-04.git  # Clone the repository
cd Thu-13-16-04  # Navigate into the project
git switch main  # Switch to main branch

make frontend backend # Build docker images
```

## 3. Configuration and Environment Setup

Create the environment variable files if they do not already exist:

```sh
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

### Root `.env`

This file configures the database initialisation and exposed host ports. Replace the values with the intended values:

```dotenv
DB_NAME=unimarket
DB_USER=unimarket
DB_PASSWORD=replace-with-your-local-password
DB_PORT=5432        # optional, 5432 by default
FRONTEND_PORT=5173  # optional, 5173 by default for dev mode (Vite)
BACKEND_PORT=8000   # optional, 8000 by default (Django backend)

```

### `backend/.env`

This file configures the backend Django service. Replace the example file contents with intended local configuration, using the same database configuration as in the root `.env`:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret    # Explained below
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1,[::1],backend
FRONTEND_URLS=http://localhost:5173
CSRF_TRUSTED_ORIGINS=http://localhost:5173
CORS_ALLOWED_ORIGINS=http://localhost:5173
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


############## App Configs/Constants ##############

# Django Settings
SECRET_KEY=replace-with-a-long-random-secret    # Explained below
DEBUG=true

# Cross Origin Settings
FRONTEND_URLS=frontend-url-1,frontend-url-2,frontend-url-3
CSRF_TRUSTED_ORIGINS=origin-1,origin-2,origin-3  # Optional, default: FRONTEND_URLS
CORS_ALLOWED_ORIGINS=origin-1,origin-2,origin-3  # Optional, default: FRONTEND_URLS

# Auth Configurations
EMAIL_VERIFICATION_TTL_HOURS=24
PASSWORD_MIN_LENGTH=8
LOGIN_MAX_ATTEMPTS=5
LOGIN_LOCKOUT_SECONDS=900

# Reservation Configurations
ORDER_RESERVATION_TTL_MINUTES=120
ORDER_MAX_OPEN_PER_USER=2

# Image Restrictions
PRODUCT_IMAGE_MAX_BYTES=5242880
PRODUCT_IMAGE_MAX_COUNT=8
PRODUCT_IMAGE_TYPES=image/jpeg,image/png,image/webp

############## Services ##############

# Database Configuration
DB_NAME=same-as-above
DB_USER=same-as-above
DB_PASSWORD=same-as-above
DB_HOST=db      # db to use the db container initialised above
DB_PORT=5432

# Redis
REDIS_HOST=redis-host
REDIS_PORT=redis-port   # optional, 6379 by default
REDIS_URL=redis://redis-host:redis-port/1  # Optional, default: concatenated by the values provided above
CELERY_BROKER_URL=redis://redis-host:redis-port/2  # Optional, default: concatenated by the values provided above
CHANNEL_REDIS_URL=redis://redis-host:redis-port/3  # Optional, default: concatenated by the values provided above

# Mail
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-google-username@gmail.com
EMAIL_HOST_PASSWORD=app-password
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=UniMarket <your-google-username@gmail.com>

# AWS S3
AWS_ACCESS_KEY_ID=your-aws-access-key-id            # Access key from AWS or Cloudflare
AWS_SECRET_ACCESS_KEY=your-aws-secret-access-key    # Secret access key from AWS or Cloudflare
AWS_S3_REGION_NAME=us-east-1                        # Region from AWS or `auto` for Cloudflare
AWS_STORAGE_BUCKET_NAME=your-s3-bucket-name         # Bucket name
AWS_S3_ENDPOINT_URL=https://domain:4566             # Endpoint URL from AWS or Cloudflare

# Stripe API
STRIPE_SECRET_KEY=your-stripe-secret-key            # Secret key from Stripe
STRIPE_WEBHOOK_SECRET=your-stripe-webhook-secret    # Explained below
```

Generate a value for `SECRET_KEY` and paste the output into the file:

```sh
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(50))"
```

To generate the `STRIPE_WEBHOOK_SECRET`, execute:

```sh
stripe login
# Follow the prompt to login in browser and execute the next step
stripe listen --all-snapshot --forward-to localhost:5173/api/payments/webhook/
# Or use the FRONTEND_PORT defined in the root .env

```

Copy the webhook secret from the output and paste it into the `STRIPE_WEBHOOK_SECRET` variable in `backend/.env`. You may use `Ctrl-C` to exit the listener after copying the secret.

### `frontend/.env`

In development, Vite proxies API (`/api`), WebSocket (`/ws`), and media requests directly to the backend. You only need your Stripe publishable key:

```dotenv
VITE_STRIPE_PUBLISHABLE_KEY=your-stripe-publishable-key
# VITE_API_TARGET is optional; defaults to same-origin with Vite proxying to backend
```

## 4. Run and Use the Application

Build and start the development stack:

```sh
make dev
```

[Optional] Create sample listings:

```sh
docker compose --profile dev exec backend python manage.py seed_demo
```

Open **http://localhost:5173**. Demo users `seller1`, `mia.okafor`, `liang.zhang`, `arjun.patel` and `admin` are created with password `Market!2026`.

### Production Deployment

In production, Nginx runs directly on the host machine (not in Docker) and reverse-proxies requests to the containerized backend:
1. Build the frontend assets: `npm --prefix ./frontend run build`
2. Start the production backend stack: `make prod` (which exposes Daphne backend on port 8000)
3. Configure the host Nginx using `nginx/nginx.conf` as a template (serving the built frontend from `frontend/dist` and proxying `/api` and `/ws` to `127.0.0.1:8000`).


