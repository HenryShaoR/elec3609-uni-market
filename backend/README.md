# Local Stripe Checkout

Checkout accepts test card payments and marks an order paid only through the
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
docker compose -f backend/docker-compose.yml up -d --no-deps --force-recreate backend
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
- `CreateCheckoutSessionView` creates a card-only, one-time Checkout Session.
  Both Session and PaymentIntent metadata contain `order_number`.
- `StripeWebhookView` verifies the raw request signature, reads the **Session**
  metadata, and queries `Order.number`. It does not handle
  `payment_intent.succeeded`. No Session/PaymentIntent/PaymentMethod IDs are
  stored on the Order or mixed in its lookup.
- `Order.mark_paid()` atomically persists `paid`, marks the product sold, and
  creates the seller notification. The webhook locks the order so concurrent
  webhook retries cannot both process a pending order. Paid and completed orders
  are skipped on retries. Database failures roll back and return an error for
  Stripe to retry; the optional WebSocket badge update runs after commit and
  cannot undo payment if Redis fails.
- `OrderViewSet` returns the current database state through `OrderSerializer`.
  `OrderDetail` fetches it on mount and displays that response's status. The
  success/cancel URLs only navigate; `completed` is a later buyer-confirmed
  handover state, separate from payment.

The investigated pending order was caused by different Stripe sandbox accounts
for Checkout and the CLI listener. Real paid Session events had the correct
order metadata but never reached the backend. After matching the listener key
and signing secret, a real hosted Checkout payment delivered HTTP 200, persisted
`paid` and `sold` with one paid notification, and the redirected page displayed
Paid on its initial fetch. No frontend timing workaround was needed.
