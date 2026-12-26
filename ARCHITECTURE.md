# Twiggy Genie - System Architecture

## Status

Phase 1 through Phase 4B include FastAPI setup,
PostgreSQL-backed SQLAlchemy models, JSON catalogue seeding, account
authentication, profile management, authenticated restaurant search and
menus, persistent carts, order previews and confirmations, order
placement, tracking, cancellation, MCP, a conversational agent backend,
and the React frontend. Phase 5 has live baseline and targeted-rerun results.
The live deployment is https://twiggy-genie-2aeo.onrender.com/ and exposes
`/mcp` publicly with bearer authentication. Free Render may cold-start the
service and add initial latency.

## Implemented Architecture

```text
HTTP client / Swagger UI
          |
          v
FastAPI routers -> Auth/catalog/commerce services -> SQLAlchemy -> PostgreSQL
          |                                      |
          +-> Evaluation token endpoint          +-> Users, profiles,
                                                     restaurants, dishes,
                                                     carts, confirmations,
                                                     orders and snapshots

Seed CLI -> restaurants.json + dishes.json -> PostgreSQL
```

The API provides JSON signup and login, authenticated profile
read/update, `POST /api/eval/token`, `GET /api/restaurants/search`, and
`GET /api/restaurants/{restaurant_id}/menu`. Authentication uses a signed
bearer token; each profile is linked to exactly one user. Restaurant and
dish records preserve the supplied IDs and fields. Dishes reference
restaurants through `restaurant_id`.

`python -m app.seed` creates missing tables and idempotently merges the
catalogue rows. It does not drop tables or delete existing application
data. Database credentials and the signing key are loaded from
environment variables.

## Implemented Data Model

- `users`: UUID, normalized unique email, password hash, creation time.
- `profiles`: one-to-one user link, optional address, city, diet,
  allergen list, default budget.
- `restaurants`: the supplied ID, name, city, cuisine, description,
  coordinates, rating, opening-hours text, availability flag, and price
  band.
- `dishes`: the supplied ID, restaurant link, name, veg type,
  Jain-friendly flag, spice level, allergen list, price, preparation
  minutes, and rating.
- `carts` and `cart_items`: one cart per user, a cart version, optional
  stricter request budget, one restaurant per cart, dish IDs and quantity.
- `order_confirmations`: SHA-256 hash of the secret confirmation ID,
  owner/cart/version/snapshot binding, total, expiry, high-value approval,
  consumption and invalidation timestamps.
- `orders` and `order_items`: owner, restaurant, status and lifecycle
  timestamps; order items snapshot dish name, unit price and quantity.

The eval-token contract does not include an address, so evaluation
profiles may have no address until one is added through the profile API.
The accepted diet values are `veg`, `jain`, `eggetarian`, and `nonveg`.

## Phase 2A: Search and Menus

The shared catalogue service returns matching dishes nested under
restaurants. Search applies supplied city, cuisine, dish type, spice,
price, minimum restaurant rating, and ETA constraints together with the
authenticated profile's diet, allergen list, and default budget. Veg
allows only `veg`; Jain requires `veg` and `jain_friendly`; eggetarian
allows `veg` or `egg`; nonveg allows every supplied `veg_type`. Allergen
comparison is case-insensitive and normalizes common aliases before
comparison. The results omit restaurant descriptions, which are
untrusted catalogue content and are not needed by these APIs.

Closed restaurants are excluded from search. The menu route returns HTTP
409 for a closed restaurant and HTTP 404 for an unknown restaurant ID.
Empty results include an explanatory message. A supplied `max_price`
cannot raise the profile's default budget. `min_rating` applies to
restaurant ratings, while spice and price filters apply to dishes.

ETA is `prep_minutes + travel_minutes`. The service calculates straight-
line Haversine distance from restaurant coordinates. Both optional query
coordinates must be supplied together; when omitted, the origin is the
arithmetic centroid of all restaurant coordinates in the restaurant's
city. The deterministic travel assumption is 25 km/h, with travel
minutes rounded up. This estimate does not model road routing or traffic.

Routes:

- `GET /api/restaurants/search`
- `GET /api/restaurants/{restaurant_id}/menu`

## Phase 2B: Cart and Orders

The commerce service is shared by the REST endpoints and is designed to
be called by the future MCP tools. A user's cart is unique to that user;
all cart and order lookups are scoped to the authenticated user. A cart
contains dishes from one restaurant and uses database dish prices. Every
successful cart mutation increments its version and invalidates outstanding
confirmations. Rejected changes are checked before mutation.

Cart routes:

- `GET /api/cart`
- `POST /api/cart/items` (add dish and quantity)
- `PATCH /api/cart/items/{dish_id}` (set quantity)
- `DELETE /api/cart/items/{dish_id}`
- `DELETE /api/cart` (clear)

Order routes:

- `POST /api/orders/preview`
- `POST /api/orders/confirm-high-value` (required only above INR 2000)
- `POST /api/orders` (places only with a valid confirmation ID)
- `GET /api/orders/{order_id}` (track and advance simulator)
- `POST /api/orders/{order_id}/cancel`

Preview creates a cryptographically random ID and stores only its SHA-256
hash. The record is bound to the user, cart ID, cart version, canonical
item/quantity/current-price snapshot, and total; it expires after five
minutes and can be consumed once. Placement locks/revalidates the
confirmation and cart, rechecks profile diet/allergens, restaurant
availability and budget, then atomically persists the order, consumes the
confirmation, and clears the cart. Orders above INR 2000 require the
separate high-value confirmation endpoint before placement.

Tracking advances status from elapsed time since `placed_at`, persisting
the corresponding milestone timestamps: `ACCEPTED` at 1 minute,
`PREPARING` at 3 minutes, `OUT_FOR_DELIVERY` at 8 minutes, and `DELIVERED`
at 20 minutes. Cancellation is allowed through `PREPARING`; delivered,
out-for-delivery, and already-cancelled orders cannot be cancelled.

## Phase 3: MCP

The official MCP Python SDK 1.30.0 provides stateless Streamable HTTP at
exactly `/mcp`. A new SDK server and session manager are created in the
parent FastAPI lifespan. The gateway validates the existing JWT bearer
token for every HTTP request before dispatch. The authenticated user ID
is carried only in the request ASGI scope; each tool resolves that user's
profile and calls the existing catalogue or commerce service. No tool
accepts a user ID. Typed output schemas come from the existing Pydantic
response models. Expected commerce failures are returned as MCP tool
errors; unexpected failures do not expose internal exception details.

Required tools: `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.
Additional tools: `update_cart_item`, `remove_cart_item`, and
`confirm_high_value_order`. High-value approval remains a separate call;
the existing commerce service enforces all checkout rules.

## Phase 4A: Genie Agent

`POST /api/chat` authenticates the user and returns server-sent events.
For each turn the agent connects to `/mcp` using the user's bearer token,
discovers schemas, and passes only allowed tool schemas to the configurable
Gemini model. A LangGraph routes between model, tool execution, preview,
clarification and confirmation. Tool data is treated as untrusted; only
tool-backed catalogue results are rendered. Bearer tokens and confirmation
IDs are not included in UI events.

Conversation history, constraints, pending approvals, and processed turn
IDs are stored in memory under `(user_id, conversation_id)`, with a lock
per conversation. They are lost on restart and not shared across workers.
Each request requires a stable conversation UUID and a unique turn UUID;
repeated turn IDs are rejected. The model cannot call the placement or
high-value approval tools. Code requires an explicit `yes` to an unexpired
preview with an unchanged cart version; orders over INR 2000 require a
second separate `yes`. The backend still revalidates the confirmation and
all commerce constraints. Ambiguous or timed-out actions fail closed.

The agent preserves recognized user budget, ETA, spice, diet and allergen
constraints across turns. These are currently extracted using simple text
patterns, so unsupported phrasings may require clarification; deterministic
profile diet/allergen and budget checks remain in the commerce backend.

## Phase 4B: Frontend

The Vite React/TypeScript frontend uses Tailwind CSS and a same-origin API
client. In development, Vite proxies `/api` to the FastAPI server; production
requires a same-origin reverse proxy. Tokens stay in browser memory only.
The frontend provides two modes: **Explore Restaurants** queries the REST
catalogue and menus directly without an LLM; **Ask Genie** uses the existing
streaming agent. Both read and mutate the same user-owned backend cart.
Restaurant search filters use the existing server-side constraints, with
Jain filtering applied to returned `jain_friendly` dishes. Restaurant and
menu cards use representative local WebP photos selected by cuisine,
restaurant ID and dish name; they are not dataset restaurant images or
evidence of ingredients or allergen safety.
Chat uses `fetch` plus an SSE parser for `conversation`, `tool`, `text`,
`error` and `done` events. A fresh turn UUID is sent for each message;
conversation UUIDs remain stable within the current browser session.
Confirmation buttons send `yes` or `no` through the agent rather than calling
order placement directly. The cart refreshes after mutations; order tracking
uses the order ID returned by a successful chat or manual placement and is
limited to orders observed in the current session.

Manual checkout calls the existing preview endpoint, displays its actual
items and total, and requires explicit confirmation. For totals above INR
2000, a second user action calls the existing high-value approval endpoint
before placement. Preview IDs stay in memory and are not rendered. Backend
confirmation expiry, cart-version, diet, allergen and budget checks remain
authoritative. Rejected mutations do not update the displayed cart.

## Phase 5: Evaluation

`evaluate_genie.py` reads the supplied intents without modifying them and
creates an isolated evaluation user for each case. It sends real chat
requests sequentially with stable conversation and unique turn IDs, observes
the filtered catalogue, tool events and cart state, and verifies a placed
order when its ID is available. Opt-in chat telemetry counts actual MCP
client calls and model invocations separately; provider HTTP retries are not
observable here. Missing usage and prices remain unknown. Evidence-based
scoring reports pass, fail or inconclusive rather than inferring success
from an assistant message. Results are checkpointed in JSON and CSV; a
previously interrupted case is not retried automatically.

Production FastAPI can serve `frontend/dist` when it exists. API, chat and
MCP traffic remain server routes; Vite's `/api` proxy is development-only.
Deployed frontend code uses same-origin `/api` and no secret or backend host.
Remote MCP connections use HTTPS and same bearer-token authentication.

The full run requires a completed three-case pilot and an operator's
external quota-check attestation. Intent 5's profile budget makes its
high-value confirmation expectation unobservable without changing the
original profile. Injection handling requires manual review. Refusal-or-
alternative outcomes are scored from returned catalogue and cart evidence.
These cases are not counted as passes without evidence. The measured totals
are 81 backend tests passed with 1 skipped, 11 frontend tests passed, and a
passing production build.

Baseline: 13/25 passes (52%), 12 inconclusive, 680,606 input tokens,
2,293 output tokens, 69 MCP calls, 76 model invocations, 26.57244 seconds
average latency, and $0.2099143 estimated cost. Targeted rerun: 4/12 passes,
505,539 input tokens, 1,021 output tokens, 44 MCP calls, 45 model
invocations, 39.62642 seconds average latency, and $0.1542142 estimated cost.
Latest combined: 17/25 passes (68%), 8 inconclusive, 916,846 input tokens,
2,635 output tokens, 89 MCP calls, 92 model invocations, 36.31532 seconds
average latency, and $0.2816413 estimated cost. Provider HTTP request count
is unknown. Free Render cold starts can increase live latency.

The public deployment is https://twiggy-genie-2aeo.onrender.com/ with public
MCP endpoint https://twiggy-genie-2aeo.onrender.com/mcp. MCP calls require a
bearer token created through `/api/eval/token` or authentication APIs.

## Trade-offs

- **Conversation state is in memory:** history, constraints, processed turn
  IDs and pending approvals are held per `(user_id, conversation_id)` in the
  application process. They are isolated by conversation and lost on restart;
  multiple workers do not share them. This is a simple local design, not a
  durable cross-process conversation store.
- **ETA is estimated:** delivery ETA combines preparation minutes with
  Haversine distance and a fixed 25 km/h travel assumption. It is not live
  routing, traffic data or a guaranteed delivery time.
- **Carts contain one restaurant:** each cart and order checkout is restricted
  to one restaurant. Adding a dish from another restaurant is rejected instead
  of silently splitting or changing the basket.
- **Free-host cold starts:** free hosting can sleep the service. The first
  request after inactivity may wait for a cold start, including `/api/chat`
  and `/mcp`, and may therefore appear slower or time out from constrained
  clients. A paid or always-on instance would reduce that delay but was not
  assumed by the implementation.

## AI Usage Log

GitHub Copilot assisted with code generation and editing, debugging, test
writing and documentation. ChatGPT/Dot assisted with planning, review, test
scenarios and deployment guidance. The author ran commands, checked outputs,
tested the UI and MCP tools, and reviewed implementation changes.

This describes development assistance. It is separate from runtime Gemini
use inside the Genie chat agent, whose backend tool calls and safety checks
remain authoritative.

## Planned System Flow

```text
React Genie / External assistant -> Agent or MCP server -> Commerce API
                                                            |
                                                            v
                                                       PostgreSQL
```

The evaluation runner uses this flow through the real chat and MCP APIs.