# Reset and seed the local database

From the repository root, load the repeatable PostgreSQL seed:

```sh
docker compose stop backend backend-prod celery
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1' < backend/seed_demo.sql
docker compose --profile dev up -d backend celery
```

For production-profile local development, start `backend-prod celery` with
`--profile prod` instead. Apply migrations before loading the seed.

This deletes all application data, including sessions, orders, reports, payment
records and two-factor devices, and resets identity sequences in one transaction.
It retains Django's migration, content-type and permission metadata.

The seed creates `admin@uni.edu` (staff/superuser), `alice@uni.edu`, `bob@uni.edu`,
`charlie@uni.edu` and `diana@uni.edu`. All five passwords are `abcd1234`.
It reuses the 28 listings and 10 ratings from the existing `seed_demo` command,
assigning them to the four students. Listings start available except the sold
keyboard and mathematics textbook associated with the demo orders.

- Bob reports Alice's **Organic Chemistry 9th ed** listing. Charlie votes to
  uphold and Diana votes to dismiss, leaving a 1:1 tie. The report stays open:
  community resolution currently requires at least three votes.
- Bob reports his paid **Mechanical keyboard** order from Alice,
  `UM-23456789`, with no votes. The order is `under_review`, with its completion
  timer paused and 167 hours remaining, matching the application's report flow.
- Alice has a completed purchase of Bob's **Engineering Mathematics 5th** textbook,
  `UM-3456789A`, for A$55. Bob has the matching earning and A$55 balance.

# Local Stripe Checkout

Checkout accepts test card payments and no-cost orders, and marks an order paid only through the
signed `checkout.session.completed` webhook at `/api/payments/webhook/`.
The Checkout Session contains `metadata.order_number`; the webhook calls
`Order.mark_paid()`. Returning to the frontend does not confirm payment.

## Start the listener

The CLI and `backend/.env` must use the **same Stripe account/sandbox**.
`stripe login` can select a different sandbox even when both have the same name.
Compare the CLI account (`stripe whoami`) with the account shown in the Stripe
Dashboard where the backend's test API key was obtained. Use `stripe switch
<account_id>` if that account is authorized in the CLI.

Alternatively, in a Bash terminal, supply the exact `STRIPE_SECRET_KEY` from
`backend/.env` privately (do not put the key in shell history):

```bash
read -r -s -p 'Backend test key: ' STRIPE_API_KEY
export STRIPE_API_KEY
stripe listen --events checkout.session.completed \
  --forward-to http://localhost:8000/api/payments/webhook/
```

Copy the listener's `whsec_...` value to `STRIPE_WEBHOOK_SECRET` in
`backend/.env`. This is separate from the Dashboard endpoint secret.
From the repository root, recreate the backend to reload Docker's environment:

```bash
docker compose --profile dev up -d --no-deps --force-recreate backend
```

Keep the listener running. Pay through the app's actual hosted Checkout using
Stripe's test card `4242 4242 4242 4242`, a future expiry, and any three-digit CVC.
Verify a `checkout.session.completed` delivery with HTTP 200, a paid database
order, and the paid state on the returned order page.

`stripe trigger payment_intent.succeeded` only checks delivery of an event this
application ignores. A synthetic `checkout.session.completed` also lacks the
real order mapping. Neither replaces testing Checkout through the app.

If a returned page still shows pending, first check the database and backend
webhook logs. A successful redirect is not proof of webhook delivery. Stripe CLI
redirects immediately, so a late webhook can race the page's initial order fetch.
The frontend already fetches current order state on mount.

Reference: https://docs.stripe.com/checkout/fulfillment

## Payment state ownership

- `Order.place()` creates the pending reservation and reserves the product.
- `CreateCheckoutSessionView` creates a one-time Checkout Session using cards
  for positive totals and no-cost Checkout for zero totals. Session metadata
  and PaymentIntent metadata (when present) contain `order_number`.
- `StripeWebhookView` verifies the raw request signature, reads the **Session**
  metadata, and queries `Order.number`. It does not handle
  `payment_intent.succeeded`. No Session/PaymentIntent/PaymentMethod IDs are
  stored on the Order or mixed in its lookup.
- `Order.mark_paid()` atomically persists `paid`, marks the product sold, and
  creates the seller notification. The webhook locks the order so concurrent
  webhook retries cannot both process a pending order. Paid, under-review and completed orders
  are skipped on retries. Database failures roll back and return an error for
  Stripe to retry; the optional WebSocket badge update runs after commit and
  cannot undo payment if Redis fails.
- `OrderViewSet` returns the current database state through `OrderSerializer`.
  `OrderDetail` fetches it on mount and displays that response's status. The
  success/cancel URLs only navigate; `completed` is a later buyer-confirmed or automatic
  handover state, separate from payment.

The investigated pending order was caused by different Stripe sandbox accounts
for Checkout and the CLI listener. Real paid Session events had the correct
order metadata but never reached the backend. After matching the listener key
and signing secret, a real hosted Checkout payment delivered HTTP 200, persisted
`paid` and `sold` with one paid notification, and the redirected page displayed
Paid on its initial fetch. No frontend timing workaround was needed.

## Automatic order completion

Payment starts a 168-hour deadline stored in PostgreSQL. Celery Beat publishes a
completion task to Redis every 10 seconds. The worker scans eligible orders and
rechecks their deadlines and open tickets under row locks before releasing funds.
Repeated or concurrent task delivery cannot settle the same order twice. Missed
runs are caught up after a restart; no seven-day task is held in worker memory.

An order-linked open/reviewing ticket pauses the deadline immediately in the
payment/ticket transaction. Buyer and seller receive an `order_updated` event over
the existing authenticated WebSocket, backed by Redis Channels. Order detail and
order lists fetch the committed state without a page refresh. Reconnecting also
refreshes state, and submitting an order report refreshes its detail immediately.
An unrelated listing report does not pause an order.

When an administrator closes the last open ticket linked to a paid order, the
order completes immediately, including seller settlement. Other unresolved
linked tickets continue to block settlement. Batch ticket resolution and direct
administrator listing moderation use the same rule. Full refunds remain refunded;
partial refunds retain their existing settlement and cannot trigger another
payout. Community/model-only resolutions resume the remaining deadline.

Legacy orders without a reliable recorded deadline are not automatically settled
by time. Buyer confirmation and final administrator ticket resolution can still
complete them. Historical timer values are never invented by the backfill.

### Running the scheduler

`make dev` and `make prod` run the Celery worker and its embedded Beat scheduler
in the dedicated `celery` container. Django starts directly in the backend
container. The one-shot `migrate` service applies migrations before either service
starts, so they cannot race to migrate a fresh database. All three services share
the backend image and database configuration. Docker restarts the backend and
Celery independently. Run one `celery` instance with Beat enabled; scaling workers
requires keeping a single Beat scheduler.

The Compose services use local Redis database 2 for the Celery broker and database
3 for Channels. For a backend started outside Docker, set `CELERY_BROKER_URL` and
`CHANNEL_REDIS_URL` in `backend/.env` to reachable Redis URLs, then run the worker
alongside the web server:

```sh
celery -A core worker --beat --loglevel=info --concurrency=2 --schedule=/tmp/unimarket-celerybeat
```

To check the worker or run one completion scan manually from the repository root:

```sh
docker compose --profile dev exec celery celery -A core inspect ping
docker compose --profile dev exec backend python manage.py complete_orders
```

Celery periodic scheduling reference:
https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html

## Backend testing

Add or update Django tests alongside changes to backend behavior. Cover a normal
user journey and relevant failures, including permissions, invalid input,
deadline boundaries, and repeated requests. Assert saved database state and
notifications as well as HTTP responses. Mock external services such as S3 and
Stripe; exercise application models and queries against the test database.

Run focused tests while developing, for example from the repository root:

```sh
docker compose --profile dev run --rm -e DB_HOST=db backend \
  python manage.py test chat.test_consumers totp storage orders.test_management_commands --noinput
```

Run `make coverage` before submitting backend changes. It runs the full Django
suite and writes `backend/htmlcov/index.html` after tests pass. PostgreSQL and
Redis are required, including for the existing concurrency and worker integration
tests; Compose starts these dependencies. Inspect missing lines in `views.py`,
`models.py`, serializers, consumers, and services. Aim for at least roughly 85%
coverage in important backend files, supported by meaningful scenario assertions.
Review individual files even when the overall percentage is high.

`make test` runs frontend linting and Django tests without collecting coverage.
The HTML coverage report shows executed code; terminal test output records
whether the scenarios passed.

## Personalised chat offers

Sellers send offers through the authenticated `/ws/notifications/` connection:

```json
{"type":"create_offer","conversation_id":123,"price":"42.50"}
```

Only the listing's trading seller can send an offer, while the listing is
available. Prices are decimal AUD amounts from zero through the listing price
at sending time, inclusive. Offers are stored with the chat message and a fixed
30-minute deadline. Both participants receive the existing `chat_message` event
with `message.type = "offer"` and an `offer` object containing its ID, price,
original price, expiry, status, and accepted order details. Validation failures
return `offer_error` to the sender. Plain message endpoints cannot create offers.

The buyer accepts through the normal `POST /api/orders/` endpoint, supplying
`product_id`, `offer_id`, and `is_delivery`. The server verifies the intended buyer,
product, deadline, and availability under database locks; it copies the stored
offer price into the order. Repeated acceptance returns the same pending order.
The listing price stays unchanged. Delivery fees and the usual 5% service
surcharge still apply. `chat_offer_updated` and `order_updated` events refresh both
participants' views after reservation. Reconnecting reloads persisted offers.

Payment continues through `/api/payments/checkout/{order_number}/`. The reservation
expires at the offer's original deadline, so checkout does not extend the offer.
The countdown disables expired offers locally; the server independently rejects
expired acceptance/payment and refunds late paid webhook deliveries through the
existing reservation handling. Cancelled or expired accepted offers cannot be
reused. Sending an offer alone does not reserve a listing.

Zero-total orders use Stripe's no-cost Checkout and are confirmed only by a signed
`checkout.session.completed` event with `payment_status = "no_payment_required"`
and `amount_total = 0`, matched to a zero-total order. Positive card totals below
A$0.50 cannot be processed by Stripe; the chat and checkout endpoint explain this
limit without increasing the agreed price.

References:
- https://docs.stripe.com/payments/checkout/no-cost-orders
- https://docs.stripe.com/currencies#minimum-and-maximum-charge-amounts
