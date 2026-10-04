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

After a signed Stripe Checkout webhook confirms `payment_status=paid`,
`Order.mark_paid()` records `paid_at` and starts **168 hours** of unpaused time.
`completion_due_at` is the running deadline; while a ticket is unresolved,
`completion_paused_at` records when the pause was observed and
`completion_remaining` stores the exact remaining duration (including subsecond
precision). A paused order displays **Under review**. `open` and `reviewing`
tickets pause it; only resolving every associated ticket (`upheld` or
`dismissed`) resumes it as `paid`. Overlapping tickets share one pause interval.
Resolution preserves existing listing takedown, high-risk and suspension outcomes;
it does not complete, cancel or refund the order.

The buyer can still confirm receipt early. Both buyer and automatic completion
use the same locked `Order.complete()` settlement and reject unresolved tickets.
Seller balance, the unique order-linked EARNING transaction and completion
notification commit in one database transaction. Retries recheck the locked order
and cannot settle it twice. All payment, ticket mutation, expiry, cancellation
and completion paths lock **product, then order, then settlement user**. The product
lock serializes ticket insertion with completion: whichever commits first takes
effect first; a ticket created after completion cannot reverse released funds.
Do not write order lifecycle state using queryset updates or admin edits.
Order admin is read-only; Report admin status edits use the model transition.
Use `Report.save()`/`resolve()` for tickets. Lifecycle queryset `update()` goes
through those transitions; bulk insertion/updates and ticket deletion are rejected.

Tickets now persist a nullable `Report.order` foreign key. A valid association
must reference the reporter's own order for the report's product and cannot be
changed after creation. The report API accepts `order_number`; omitting it uses
the buyer's current pending/paid/under-review/completed order, preserving the
previous moderation UI association. Explicit `order_number: null` creates an
unrelated listing report. A report from someone without a matching order stays
unassociated and never affects a timer. Multiple associated tickets are allowed;
duplicate unresolved unrelated listing reports remain blocked.

### Migration policy

Apply migrations before starting the completion worker. Existing orders receive
nullable timer fields. For orders still `paid`, the existing `closed_at` is copied
to `paid_at` when present, since that timestamp still records payment in this
state. Completed orders' mutable `closed_at` is **not** treated as payment time.
No existing paid/completed order receives an automatic deadline: historical
pause intervals were never stored and cannot be reliably reconstructed. Legacy
paid orders remain eligible for buyer confirmation after all tickets resolve.
Do not initialize their deadlines from order creation, a redirect, migration time
or ticket resolution. Any future historical reconciliation must use verified
payment and complete pause evidence.

Existing reports are associated only when exactly one matching buyer/product
order in pending/paid/completed state existed by the report's creation time.
Reports predating the order, reports with multiple candidates, and unrelated
reporters are left unassociated for manual inspection. This deliberately
conservative rule retains the previous UI's buyer association without guessing
between orders. An unresolved linked ticket changes an existing paid order to
under review at migration time; that pause timestamp is an **observation**, not
an invented historical opening time. Resolution restores paid with no deadline.
Historical transactions are not linked by guessing descriptions or amounts.
The data backfill has no automatic reverse. A full schema rollback removes these
fields; use a database backup and maintenance window, and restore `under_review`
orders to `paid` before reversing the status-width migration.

### Scheduler

Run manually from `backend/`:

```sh
python manage.py migrate
python manage.py complete_orders
```

The Compose `order-completion` service runs the command every **60 seconds**
(after each invocation finishes), with automatic restart and the same database
configuration as the backend:

```sh
docker compose -f backend/docker-compose.yml exec -T backend python manage.py migrate
docker compose -f backend/docker-compose.yml up -d order-completion
```

For non-Compose deployments, run `complete_orders` every minute using cron or
your platform scheduler, for example (replace the absolute paths):

```cron
* * * * * cd /srv/unimarket/backend && /srv/unimarket/venv/bin/python manage.py complete_orders >> /var/log/unimarket-completion.log 2>&1
```

Completion occurs on the first successful run at/after the deadline, never
before it. Monitor worker errors and restart/retry after failure; reruns and
concurrent workers are safe. `expire_orders` remains a separate command for
unpaid reservations. Browser countdowns only display server-owned timer state;
they never initiate settlement.
