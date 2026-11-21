# UniMarket

**UniMarket** is a peer-to-peer campus second-hand marketplace for university students to buy and sell textbooks, electronics, furniture, and dorm essentials with verified `.edu` accounts, real-time chat, and escrow payments.

## System Architecture

- **Backend**: Modular **Django** architecture organized into nine domain apps (`accounts`, `totp`, `storage`, `catalog`, `chat`, `core`, `payments`, `orders`, `moderation`), served via **ASGI (Daphne)** with **Django Channels** for WebSockets and **Celery** for background tasks.
- **Data & Messaging**: **PostgreSQL** for relational persistence, **Redis** for caching, Celery broker, and Channels layer, and **AWS S3 / Cloudflare R2** for product media storage.
- **Frontend**: **React 19**, TypeScript, Vite, and Tailwind CSS v4.
- **Infrastructure**: Containerized with Docker Compose (`dev` and `prod` profiles) and host **Nginx** reverse proxying static assets, `/api`, and `/ws`.

## Key Features

- **University Verification & TOTP 2FA**: `.edu` email verification with timed tokens, account lockout protection, and Time-based One-Time Password (TOTP) two-factor authentication.
- **Real-Time Chat & Offers**: WebSocket-powered buyer–seller messaging, live negotiation, and instant offer updates over Django Channels.
- **Order Reservation State Machine**: Automated 120-minute checkout reservation locks backed by Celery countdown tasks to prevent double-selling.
- **Stripe Connect Marketplace**: Platform application fees, payment holds, and seller payout onboarding via Stripe Connect.
- **Community Moderation**: User-driven reporting and peer-review dispute workflows alongside admin moderation.

## Setup & Running

### Prerequisites

- Docker & Docker Compose
- Stripe account with Connect enabled (and Stripe CLI for local webhook forwarding)
- S3-compatible bucket (AWS S3 or Cloudflare R2) and SMTP credentials (Resend or Gmail App Password)

### Environment Configuration

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

Generate a Django `SECRET_KEY`:

```bash
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_urlsafe(50))"
```

### Development & Production

```bash
make dev     # Start dev stack (DB, Redis, Celery, Daphne, Vite) + Stripe webhook listener
make prod    # Start production backend containers (exposed on port 8000 for host Nginx)
make test    # Run frontend lint and Django backend test suite
make clean   # Stop containers and remove build markers
```
