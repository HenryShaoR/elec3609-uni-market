# Relay — Lo-Fi Wireframe Prototype (ELEC3609)

Clickable low-fidelity wireframes for **Relay**, a student-only second-hand trading web application.
Grayscale only, desktop layout. *Pass it on to the next student.*

## Files

| File | Purpose |
| --- | --- |
| `index.html` | **Open this in a browser.** Standalone runnable prototype. |
| `campustrade-wireframes.html` | Source of truth. No `<!doctype>/<html>/<head>/<body>` — the Artifact host supplies those. |
| `build-standalone.sh` | Regenerates `index.html` from the source. Run after every edit to the source. |

## Screens

| Screen | States it demonstrates |
| --- | --- |
| Registration | valid form · validation errors · registered + email verification |
| Login | default · invalid credentials · after verification |
| Product Browse | live filters · empty result · guest vs authenticated |
| Product Detail | buyer/available · reserved · sold · owner view · deleted |
| Create / Edit Listing | create · edit (pre-filled) · missing required fields |
| Messages | thread open · no conversations · non-participant denied |
| Checkout / Reserve | select method · face-to-face · delivery · payment success · payment failed |
| Transactions | active · completed · transaction detail |
| Saved Products | saved items (available/reserved/sold) · empty |
| User Profile | view · edit · 5 tabs (listings, transactions, ratings, reports, appeals) |
| Report & Appeal | report form · report status · appeal form · appeal submitted |
| Admin Dashboard | reports · report detail · action taken · appeals · appeal detail · decided |
| Rating | completed transaction · rating dialog · submitted · already rated |
| Navigation Flows | the 10 flows, every node clickable |

## Controls (left rail and header)

- **Signed in as** — Guest / Student / Admin. Changes the navigation and which actions are enabled;
  guest-only actions redirect to Login. Admin is required for the dashboard.
- **Screen state** (top right) — steps a screen through its error, empty, reserved, sold, suspended
  and payment states.
- **Theme** — light / system / dark. Both themes are pure grayscale.

## Conventions

Status is encoded by **outline, dash and fill**, never by colour, so the wireframes stay readable
in grayscale: `Available` outline · `Reserved` dashed · `Sold` filled · `Suspended` double-stroke
hatched · `Failed` hatched.

Requirement-ID annotations were removed at the client's request — the screens carry no `FR` tags and
no `W#` labels. Screens are addressed by name; the internal JS keys (`W1`…`W13`) remain as
identifiers only and never appear on screen. The source carries no HTML, CSS or JS comments.

## Test account

Every screen is populated with one signed-in account:

| Field | Value |
| --- | --- |
| Username | `oscartest` |
| Email | `oscartest@oscartest.com` |
| Display name | Oscar Test |
| Administrator account | `oscartest.admin` |
| Accepted email domain | `@oscartest.com` (registration rejects anything else) |
| App URL shown in the browser chrome | `relay.oscartest.com` |

Counterparties (`m.okafor`, `l.zhang`, `a.patel`, `s.nguyen`, `k.brown`) are deliberately left as
distinct users — a marketplace screen needs a buyer *and* a seller to read correctly.
