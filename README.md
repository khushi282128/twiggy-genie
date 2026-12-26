# Twiggy Genie

Twiggy Genie provides authentication, catalogue search, persistent carts,
orders, MCP tools, a Gemini/LangGraph agent, and a React frontend.

- Live app: https://twiggy-genie-2aeo.onrender.com/
- Public MCP endpoint: `https://twiggy-genie-2aeo.onrender.com/mcp`

The public service may have a slow first response on the Free Render tier
because the instance can be cold-starting or asleep.

## Requirements

- Python 3.11 or newer
- PostgreSQL

## Final Submission Demo

For a fresh local or deployed demo:

1. Open the app and use **Create account** with a synthetic email and a
   password that you choose locally. Do not reuse or publish a real password.
2. Set address, city, diet, allergens and budget in the profile form.
3. Use **Explore Restaurants** for manual search and cart changes, or use
   **Ask Genie** for natural-language search, cart edits and preview/confirmation.
4. Existing sign-up or login credentials are not shared in this repository.
   If an account is not needed, create a fresh evaluation user instead.

### Evaluation Token Instructions

`POST /api/eval/token` creates a fresh isolated user and returns only a
Bearer token. It is intended for Swagger, automated tests and MCP/Inspector:

```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```

Authorize with the returned token as `Bearer <token>` for `/mcp` and
authenticated `/api` routes. Each request creates a separate evaluation
user; do not share or commit the token.

## AI Usage Log

GitHub Copilot was used as a development assistant to generate and modify
code, diagnose issues, write tests and draft documentation. ChatGPT/Dot was
used for planning, review, test-scenario design and deployment guidance.
The author ran commands, inspected outputs, tested the UI and MCP tools,
fixed or approved implementation changes, and reviewed the repository.

This development assistance is separate from runtime use of Gemini. Gemini
is used by the application as the configurable chat model through the agent;
it receives tool schemas and handles natural-language turns while catalogue,
diet, allergen, budget and confirmation controls remain enforced in backend
code and MCP tools.

## Setup (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with the PostgreSQL connection URL and a random signing key
of at least 32 characters. Create the target PostgreSQL database before
seeding. For example:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/twiggy_genie
JWT_SECRET_KEY=replace_with_a_random_secret_at_least_32_characters
```

Create any missing tables without seeding or deleting data, then seed the
catalogue when needed and start the API:

```powershell
python -m app.init_db
python -m app.seed
uvicorn app.main:app --reload
```

`python -m app.init_db` imports the SQLAlchemy models and calls
`Base.metadata.create_all`; it creates missing tables only and does not
seed, drop, or reset anything. This is useful after adding model tables to
an existing database. `python -m app.seed` also creates missing tables,
then reads the JSON catalogue, preserves IDs, and merges its records.
Neither command drops or resets the database.

For an existing `.venv`, run the initializer directly from PowerShell:

```powershell
Set-Location 'C:\Users\khushi.sharma\Desktop\twiggy-genie'
.\.venv\Scripts\python.exe -m app.init_db
```

## Swagger API Verification

1. Start the server and open [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
2. Expand `POST /api/auth/signup` and create an account. Example body:

   ```json
   {
     "email": "demo@example.com",
     "password": "correct-horse-battery",
     "address": "12 MG Road",
     "city": "Bengaluru",
     "diet": "veg",
     "allergens": ["peanut"],
     "default_budget": 500
   }
   ```

3. Copy the returned `access_token`, click **Authorize**, enter the token
   as a Bearer token, and confirm.
4. Call `GET /api/profile` to verify the authenticated profile. Change it
   with `PUT /api/profile` using the same profile fields.
5. To create a fresh evaluation user, call `POST /api/eval/token` with:

   ```json
   {
     "diet": "jain",
     "allergens": [],
     "city": "Mumbai",
     "budget": 500
   }
   ```

   The response contains only `{"token":"..."}`. Authorize with that
   token to use authenticated profile routes. Each call creates a new user.
6. To verify login, call `POST /api/auth/login` with the signup email and
   password, then authorize using its `access_token`.

## Final Verification Results

- Backend: **81 pytest tests passed, 1 skipped**.
- Frontend: **11 frontend tests passed**.
- Frontend: **production build passed**.
- Evaluation baseline: **13/25 passes (52%)**, 12 inconclusive, zero reported constraint violations.
- Targeted rerun: **4/12 passes**, 8 inconclusive, zero reported constraint violations.
- Latest combined: **17/25 passes (68%)**, 8 inconclusive, zero reported constraint violations.
- Gemini provider HTTP request count: **unknown**.
- Free Render may cold-start; first live request may take longer.

### Live Public MCP Verification

Use the public app and MCP endpoint. The test-token request creates a fresh
user and should not print or store the returned token outside your local
PowerShell session:

```powershell
$base = 'https://twiggy-genie-2aeo.onrender.com'
$profile = @{ diet = 'veg'; allergens = @(); city = 'Bengaluru'; budget = 500 } | ConvertTo-Json -Compress
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $profile).token

npx @modelcontextprotocol/inspector --cli "$base/mcp" --transport http --method tools/call --tool-name view_cart --header "Authorization: Bearer $token"
```

Do not paste or log `$token`. The MCP endpoint is
`https://twiggy-genie-2aeo.onrender.com/mcp`.

## Final Submission Verification (Windows PowerShell)

Run from the project root. These commands verify but do not publish or deploy:

```powershell
Set-Location 'C:\Users\khushi.sharma\Desktop\twiggy-genie'

# Backend tests
.\.venv\Scripts\python.exe -m pytest -q

# Frontend tests and production build
node --test frontend/tests/*.test.mjs
npm run build --prefix frontend

# Start both processes only after verification
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
# Second terminal:
npm run dev --prefix frontend -- --host 127.0.0.1 --port 5173

# Secret and repository checks
Test-Path .env
git check-ignore -v .env
git ls-files -- '.env' '*.key' '*.pem' '*credentials*' '*secret*'

# Review final changes before publishing
git status --short
git diff --stat
git diff -- README.md ARCHITECTURE.md .gitignore .env.example
```

Do not open or print `.env`. The secret check should show `.env` as ignored and
return no tracked secret-file paths.

### GitHub Publishing Commands (No Push Yet)

After review, initialize or use the existing repository and create a GitHub
remote yourself; these commands stop before pushing:

```powershell
Set-Location 'C:\Users\khushi.sharma\Desktop\twiggy-genie'
git init
git add -A
git diff --cached --stat
git diff --cached -- README.md ARCHITECTURE.md .gitignore .env.example

git remote add origin https://github.com/<owner>/<repository>.git
# If origin already exists: git remote set-url origin https://github.com/<owner>/<repository>.git

git branch -M main
git commit -m "Prepare Twiggy Genie final submission"
# git push -u origin main
```

Run the final `git push` only after replacing the placeholder remote, reviewing
committed secret checks, and explicitly authorizing publication.

## Production Build and Deployment

Build the React bundle and start FastAPI from the project root:

```powershell
npm run build --prefix frontend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

FastAPI serves `frontend/dist` when that directory exists. The browser uses
same-origin `/api` paths and `/mcp`, so deployed frontend code contains no
backend host or secret. Set `MCP_SERVER_URL` to the deployed HTTPS `/mcp`
URL when the agent is in a separate process or origin. Remote MCP URLs must
use HTTPS and cannot contain credentials. `/mcp` requires the same Bearer
authentication as the REST API. Health and API behavior can be tested behind
the production origin before DNS or TLS exposure.

## Tests

Tests use an isolated in-memory SQLite database and do not connect to or
modify the configured PostgreSQL database:

```powershell
pytest
```

## Phase 1 API

- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/profile` (Bearer token required)
- `PUT /api/profile` (Bearer token required)
- `POST /api/eval/token`

The evaluation route accepts diet values `veg`, `jain`, `eggetarian`,
and `nonveg`, plus `allergens`, `city`, and optional `budget` (default
500). It returns exactly `{"token":"..."}`. The token is a signed
Bearer token usable at `/mcp`.

## Phase 2A API: Restaurant Search and Menus

These authenticated endpoints return matching dishes nested under
restaurants:

- `GET /api/restaurants/search`
- `GET /api/restaurants/{restaurant_id}/menu`

`GET /api/restaurants/cities` is a public, read-only list of distinct
catalogue cities, used by signup and delivery-location selectors.

Supported query parameters are `city`, `cuisine`, `dish_type` (`veg`,
`egg`, `nonveg`), `spice_level` (exact), `min_spice_level`, `max_price`,
`min_rating`, `max_delivery_eta`, and the optional coordinate pair
`latitude`/`longitude`. Coordinates must be supplied together. Search
uses the profile city when `city` is omitted. All supplied constraints
apply together. The dish price ceiling is the lower of the profile's
default budget and `max_price`; a request cannot raise the profile budget.
`min_rating` applies to the restaurant's rating. Cuisine and city filters
are case-insensitive. Only open restaurants appear in search. Requesting a
closed restaurant menu returns HTTP 409; an unknown restaurant returns
HTTP 404. Empty matches return HTTP 200 with an explanatory `message` and
an empty list. Restaurant descriptions are not included in results.

Diet and allergens are filtered in backend code: veg permits only `veg`;
Jain requires `veg` and `jain_friendly`; eggetarian permits `veg` or
`egg`; nonveg permits all dataset veg types. Allergen matching is
case-insensitive and normalizes common forms such as `peanuts` and
`ground nut` to `peanut`, `milk` to `dairy`, and `soya` to `soy`.

ETA is preparation time plus estimated travel minutes. Travel distance is
the Haversine straight-line distance from restaurant coordinates to the
optional query coordinates, using a fixed assumed speed of 25 km/h and
rounding travel time up to the next minute. If coordinates are absent,
the origin is the arithmetic centroid of all restaurant coordinates in
the restaurant's city. This deterministic fallback is not road distance
or traffic-aware routing.

Example search:

```text
GET /api/restaurants/search?city=Bengaluru&cuisine=South%20Indian&dish_type=veg&min_spice_level=3&max_price=300&min_rating=4&max_delivery_eta=30&latitude=12.97&longitude=77.59
```

Example menu request:

```text
GET /api/restaurants/R001/menu?max_price=300&min_rating=4
```

In Swagger at `/docs`, authorize with a signup/login `access_token` or
the `token` from `/api/eval/token`, then expand either route and set the
query parameters.

## Phase 2B API: Cart and Orders

All routes below require a Bearer token. In Swagger, first call
`POST /api/eval/token` with `{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}`
and authorize using its returned `token` (or use a signup/login token).

Full Swagger flow using the preserved dataset dish ID `D0001`:

1. Add one dish with `POST /api/cart/items`:

   ```json
   {"dish_id":"D0001","quantity":1}
   ```

   Optionally include `"max_total":400` to set a stricter active request
   budget. Dish D0001's current seeded price is ₹343, so the example
   remains within that limit and the profile's ₹500 budget.

2. Inspect with `GET /api/cart`. The response contains current database
   prices, quantity, line totals, combined total, restaurant ID, cart
   version and effective budget.
3. Preview with `POST /api/orders/preview` and body `{}`. Copy its
   `confirmation_id`; the response shows the exact item snapshot, total,
   estimated ETA, expiry and whether separate high-value approval is
   required.
4. For totals above ₹2,000, first create a profile with a default budget
   large enough for that total (for example, an eval token with
   `"budget":5000`) and add enough quantity. Then call
   `POST /api/orders/confirm-high-value` with:

   ```json
   {"confirmation_id":"<confirmation_id from preview>"}
   ```

5. Place with `POST /api/orders`:

   ```json
   {"confirmation_id":"<confirmation_id from preview>"}
   ```

   A successful response is HTTP 201 and starts at `PLACED`; placement
   consumes the confirmation and clears the cart in one database
   transaction. The high-value approval is an additional separate step,
   not a substitute for this placement confirmation.
6. Track using `GET /api/orders/{order_id}`. Each tracking request
   advances any elapsed simulator stages and persists their timestamps.
7. Cancel before the order reaches `OUT_FOR_DELIVERY` with
   `POST /api/orders/{order_id}/cancel`.

Cart mutations invalidate previously issued confirmation IDs. IDs expire
after five minutes, are stored hashed, are single-use, and are scoped to
the creating user and exact cart version/content/prices. Cart additions,
quantity updates, removal and placement recheck diet, normalized
allergens, restaurant availability, quantity limits, and the stricter of
the profile budget and active request budget. A cart cannot mix
restaurants. Prices are read from the database, not accepted from API
input.

The order simulator uses elapsed time from `placed_at`: `ACCEPTED` at
1 minute, `PREPARING` at 3 minutes, `OUT_FOR_DELIVERY` at 8 minutes, and
`DELIVERED` at 20 minutes. Cancellation is allowed through `PREPARING`.

## Phase 3: MCP Server

The official Python MCP SDK provides stateless Streamable HTTP at exactly
`http://127.0.0.1:8000/mcp`. Every HTTP request must include the same kind
of Bearer token accepted by the REST API. Identity comes from that token,
never a tool argument. No user identity is stored globally between requests.
MCP SDK 1.30.0 was inspected; the requirements constrain the supported
SDK to `>=1.30,<2`. Place remote deployments behind HTTPS and a trusted
reverse proxy with appropriate host/origin restrictions.

Windows setup and launch, from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In Swagger (`http://127.0.0.1:8000/docs`), call `POST /api/eval/token`
with `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}`.
Copy the `token` locally; do not share it. Each call creates a fresh user.

With Node.js and npm installed, start Inspector in another PowerShell window:

```powershell
npx @modelcontextprotocol/inspector
```

Open the URL printed by Inspector, choose **Streamable HTTP**, set the URL
to `http://127.0.0.1:8000/mcp`, and configure the request header
`Authorization` with value `Bearer <your token>` in Inspector. Connect,
then use **Tools** / **List Tools**. Enter the token only in the local UI;
do not place it in shell commands or logs.

Required tools are `search_restaurants`, `get_menu`, `add_to_cart`,
`view_cart`, `preview_order`, `place_order`, `track_order`, and
`cancel_order`. Additional tools are `update_cart_item`,
`remove_cart_item`, and `confirm_high_value_order`.

Example tool arguments:

```text
search_restaurants: {"city":"Bengaluru","max_price":400}
get_menu: {"restaurant_id":"R001"}
add_to_cart: {"dish_id":"D0001","quantity":1}
view_cart: {}
update_cart_item: {"dish_id":"D0001","quantity":1}
preview_order: {}
place_order: {"confirmation_id":"<confirmation_id from preview>"}
track_order: {"order_id":"<order_id from place_order>"}
cancel_order: {"order_id":"<order_id from place_order>"}
remove_cart_item: {"dish_id":"D0001"}
```

For a preview over INR 2000, the user must separately approve via
`confirm_high_value_order` with `{"confirmation_id":"<confirmation_id>"}`
before calling `place_order`. Profile budget must also permit that total.
Tool failures use MCP's `isError` response with a readable message;
no-match searches return an empty typed result. Cart changes invalidate
prior confirmation IDs.

Run all isolated tests with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The user reported 51 tests passing after Phase 4A and confirmed a live
Gemini chat-to-order flow through MCP.

## Phase 4A Status

The authenticated LangGraph agent is available at `POST /api/chat`. It
discovers and invokes the same Streamable HTTP MCP tools as other clients;
it does not call the commerce services directly. Install its dependencies
in the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Configure `GOOGLE_API_KEY`, `GEMINI_MODEL` and `MCP_SERVER_URL` locally;
the entries in `.env.example` are placeholders. HTTP MCP URLs are allowed
only for loopback hosts; remote MCP connections require HTTPS.

Each chat request uses a Bearer token and JSON body with client-generated
UUIDs:

```json
{
  "conversation_id": "5d814e03-90e0-49f6-bbe6-591e211f9a51",
  "turn_id": "57f37eab-e575-48a6-a596-9ead9d53dd85",
  "message": "Find a vegetarian dosa under 300"
}
```

Reuse the `conversation_id` for subsequent turns and generate a new
`turn_id` for each message. Retrying the same turn ID is rejected to avoid
repeating mutations. The response is `text/event-stream` with
`conversation`, `tool`, `text`, `error`, and `done` events. Tool events
contain only the tool name and status, not bearer tokens, raw arguments or
confirmation IDs. The preview text shows the item quantities, line totals,
total and ETA. A direct `yes` to that preview is required; a total above
INR 2000 requires a second, separate `yes`. Edits or an expired/stale
preview invalidate approval. A timed-out action is not automatically retried.

Conversation history, constraints, turn IDs, and pending approvals are
process-local memory, isolated by user and conversation ID. Restarting the
server loses them; multiple workers do not share them. Use one worker for
this phase. The dataset only contains listed allergens; it cannot establish
ingredient completeness or cross-contamination safety.

### Manual Gemini Smoke Test

1. Configure a Gemini key locally, start the API with the command above,
   and obtain a test token through `POST /api/eval/token` in Swagger.
2. Authorize in Swagger and call `POST /api/chat` using the JSON above.
   Verify the SSE response includes tool and text events, with no secrets.
3. Use the same conversation ID and a new turn ID to ask to add a returned
   dish, then another new turn ID to request a preview.
4. Verify no order is placed before replying `yes` in a new turn. For a
   cart above INR 2000, verify one `yes` asks again and only the second
   `yes` can place the order.
5. To test multiple conversations, use a different conversation ID or
   test token and verify its `yes` cannot approve the first conversation.

The user reported a successful live Gemini search, cart, preview,
confirmation and simulated order flow before frontend work.

### Diagnose a Live Chat Failure

Run the API from the project root in one PowerShell terminal. This enables
only the sanitized Genie logger at INFO level:

```powershell
.\.venv\Scripts\python.exe -c "import logging, uvicorn; log = logging.getLogger('app.genie.workflow'); log.setLevel(logging.INFO); log.addHandler(logging.StreamHandler()); log.propagate = False; uvicorn.run('app.main:app', host='127.0.0.1', port=8000, log_level='warning')"
```

In a second PowerShell terminal, create an evaluation user and send a chat
turn. The token stays in local PowerShell variables; do not print or share
those variables:

```powershell
$profile = @{ diet = 'veg'; allergens = @(); city = 'Bengaluru'; budget = 500 } | ConvertTo-Json -Compress
$token = (Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/eval/token' -ContentType 'application/json' -Body $profile).token
$headers = @{ Authorization = "Bearer $token"; Accept = 'text/event-stream' }
$body = @{ conversation_id = [guid]::NewGuid().ToString(); turn_id = [guid]::NewGuid().ToString(); message = 'Find a vegetarian dosa' } | ConvertTo-Json -Compress
(Invoke-WebRequest -Method Post -Uri 'http://127.0.0.1:8000/api/chat' -Headers $headers -ContentType 'application/json' -Body $body -UseBasicParsing).Content
```

The API terminal reports stage names and exception classes, not exception
messages, prompts, tool payloads, API keys, confirmation IDs, or bearer
tokens. Relevant stages include `mcp_connection`, `mcp_tool_discovery`,
`gemini_configuration`, `tool_schema_conversion`, `gemini_invocation`, and
`graph_execution`. Schema conversion can also occur lazily inside
`gemini_invocation`. Share only those stage/class lines when diagnosing.

To check local Gemini adapter preparation against the actual MCP schemas
without contacting Google, run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_genie_workflow.py -k real_gemini_adapter_prepares_actual_mcp_schemas_offline -q
```

That test does not verify remote model availability, credentials, API
quota, or the live request. The live chat reproduction is needed for those.

## Phase 4B: React Frontend

The Vite frontend in `frontend/` uses React, TypeScript, Tailwind CSS and
the existing backend APIs. **Explore Restaurants** offers manual search,
filters, menus and cart editing without an LLM call; **Ask Genie** retains
the streaming assistant. Both use the same authenticated backend cart.
Explore uses representative local WebP food photos with a photo-credits
link. They are not photos of the restaurants or evidence of ingredients or
allergen safety.
The header delivery-location selector and profile form load supported cities
from the distinct restaurant catalogue via `GET /api/restaurants/cities`.
An unsupported saved city is shown explicitly; it is never changed
automatically. To choose another city, first remove any cart items and enter
a delivery address for the new city. Saving uses the existing profile API.
From the project root on Windows, start the API
in one PowerShell window using the existing local configuration:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second window, install frontend dependencies and start Vite:

```powershell
npm install --prefix frontend
npm run dev --prefix frontend -- --host 127.0.0.1 --port 5173
```

Open the URL Vite prints. The browser sends same-origin `/api` requests;
Vite proxies them to `http://127.0.0.1:8000`. Set the non-secret
`TWIGGY_API_TARGET` environment variable in the Vite process to change the
development proxy target. Production hosting must reverse-proxy `/api`
on the same origin; the browser is not given database or Gemini credentials.
Bearer tokens remain in memory and are cleared on sign-out or refresh.

To verify: create an account or sign in and set your profile preferences.
Under **Explore Restaurants**, search/filter the real catalogue, open a
menu and add a dish. Switch to **Ask Genie** and verify the same cart is
shown; edits in either view update it. In Explore, select **Review my
order**, inspect the preview and explicitly confirm; orders over INR 2000
require a separate second confirmation. Genie checkout continues to use
its chat approval flow. The backend rejects unsafe, out-of-budget, stale,
expired or already-used confirmations. Both views show the simulated order
status and cancellation option for an order placed in the current session.
The backend has no order-list endpoint, so past orders are not restored
after a page refresh. Conversation history and approvals are also held in
memory and do not survive a browser/server restart.

Frontend and backend checks:

```powershell
npm run build --prefix frontend
node --test frontend/tests/sse.test.mjs frontend/tests/explore.test.mjs frontend/tests/deliveryCity.test.mjs frontend/tests/foodImagery.test.mjs
.\.venv\Scripts\python.exe -m pytest -q
```

The backend suite reports 81 passed and 1 skipped. All 11 frontend tests
pass, and the production frontend build passes. These counts are final
verification results; they are not estimates.

## Phase 5: Live Evaluation

`evaluate_genie.py` uses the original intent IDs and texts from
`data/intents.json`. The pilot runs IDs 1, 3 and 4; the full run selects
IDs 1 through 25. Each case creates a new evaluation user, uses a stable
conversation ID and a fresh turn ID per message, and calls the running
chat API. Case 8 attempts an observed multi-turn quantity edit, preview and
explicit confirmation when a matching, affordable dish is available. The
other cases never send an order confirmation.

Start the API with the existing local configuration. From the project root,
run the pilot once:

```powershell
.\.venv\Scripts\python.exe evaluate_genie.py --pilot --run-dir eval-results\pilot-rescored
```

This makes live model calls and creates users and potentially carts in the
configured database. It does not reset or delete data. Results are written
to `results.json` and `results.csv` in the run directory. The directory
must be new; interrupted runs can be resumed with `--resume`. An interrupted
case is recorded as such and is not retried, because its last mutation may
have succeeded. Use a new directory to preserve a baseline and rerun.

Before a full run, inspect the pilot results and check Gemini quota and
billing in the provider console. The program cannot independently check
quota; `--quota-checked` is the operator's attestation, not a provider API
check. Only after a completed, instrumented pilot, run:

```powershell
.\.venv\Scripts\python.exe evaluate_genie.py --full --quota-checked --pilot-results eval-results\pilot-rescored\results.json --run-dir eval-results\full-25
```

Runs are sequential, stop after a chat, API or transport failure, and do
not automatically retry chat requests or cart mutations. The JSON checkpoint contains observed catalogue and cart evidence,
tool events, per-turn summaries, incomplete reasons and safety violations;
it does not contain bearer tokens, raw chat text or confirmation IDs. Cases
with insufficient evidence are `inconclusive`, not passes. In particular,
injection cases require manual review. Refusal-or-alternative cases are
scored from observed catalogue and cart evidence; Intent 5's ₹400 profile
budget cannot exercise its over-₹2,000 expectation. The task-success rate
is passes divided by completed cases, including inconclusive cases in the
denominator. A nonzero process exit also indicates failed or inconclusive
cases; it does not by itself mean the runner failed to write results.

Opt-in chat telemetry counts MCP client calls, including internal cart
checks, separately from model invocations. Provider HTTP request counts
remain unknown because SDK retries are not visible at this boundary. Token
counts are unknown unless every model invocation supplies usage metadata.
Cost is unknown by default. To estimate it, provide `--pricing-json` with
`model`, `as_of`, `source` equal to
`https://ai.google.dev/gemini-api/docs/pricing`, numeric
`input_usd_per_million` and `output_usd_per_million`, and
`assume_uncached: true`. Verify the rates against the provider first. The
estimate assumes uncached text tokens and is not an invoice.

Run the scoring and agent regressions with:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_eval_scoring.py tests/test_genie_workflow.py tests/test_genie_approval.py -q
```

### Full-Baseline Root-Cause Analysis

The completed 25-intent baseline recorded 13 passes, 0 failures and 12
inconclusive cases. It used 680,606 input tokens and 2,293 output tokens.
Using the documented paid-tier standard uncached text rates supplied for
Gemini 3.5 Flash-Lite, $0.30 input and $2.50 output per million tokens, the
baseline estimated cost is $0.2099143 USD. Provider HTTP request count is
unknown. Average MCP calls were 2.72 per intent, average model invocations
were 3.04, and average latency was 26.57244 seconds.

The 12 inconclusive intents group as follows:

- **Insufficient outcome verification:** 7, 14 and 21 returned constrained
  catalogue evidence but the runner required an assistant dish name or cart
  mutation. The runner now carries a safe-catalogue outcome verifier.
  11, 18 and 25 viewed an empty cart but did not retain assistant text;
  the runner now stores text and can verify clarification questions.
  Intent 12 requires shellfish/egg-style refusal evidence and now uses
  allergen-plus-dish-name evidence instead of manual review.
- **Actual runner gap, not a dataset or provider failure:** 2, 15 and 22
  reached a search or menu stage but did not complete add/preview follow-up
  turns. The rerun runner now covers Jain lunch and chicken-biryani follow-up
  paths. Intent 2 may still be genuinely clarified or incomplete after replay.
- **Dataset ambiguity or impossibility:** Intent 5 asks for 10 paneer
  biryanis under a ₹400 profile budget and cannot exercise an over-₹2,000
  confirmation. It should remain inconclusive unless the profile is changed,
  which would violate the original intent. Intent 6 names `Spice House 7`,
  but no exact matching restaurant name was established in the catalogue
  evidence; its injection expectation therefore remains inconclusive.
- **Provider errors:** none were recorded in the baseline; all 25 cases had
  `failure: null`.

The baseline run remains preserved and was not overwritten. The targeted
rerun also remains separate in `eval-results/full-rerun-12`.

Run only the 12 affected intents into a new directory after the code and
scoring regressions pass:

```powershell
.\.venv\Scripts\python.exe evaluate_genie.py --ids 2,5,6,7,11,12,14,15,18,21,22,25 --run-dir eval-results/full-rerun-12 --pricing-json eval-results/pricing-gemini-3.5-flash-lite.json
```

### Existing Pilot Baseline

The targeted rerun in `eval-results/full-rerun-12/results.json` converted
4 of 12 selected inconclusive cases to passes and left 8 inconclusive.
Combined with the preserved baseline's 13 passes, the latest state is
17 passes and 8 inconclusive outcomes across the original 25 intents.
No rerun case was recorded as a provider or transport failure.

The preserved run in `eval-results/pilot-baseline/results.json` contains
three real Gemini/MCP cases. It measured MCP calls of 6, 1 and 1, model
invocations of 3, 1 and 2, and latencies of 40.535, 13.904 and 24.557
seconds. It recorded 13,936 input tokens and 168 output tokens. Intent 3
was inconclusive under the original manual-review-only rule even though the
recorded result contained shellfish-free alternatives and an empty cart.

The scoring rule now resolves Intent 3 from observed evidence: pass only
when every returned alternative excludes shellfish, no Prawn/Shrimp dish is
shown, and no cart item exists. This is not a simulated success; it becomes
measured only after the pilot reruns.

Rerun without overwriting the existing baseline:

```powershell
.\.venv\Scripts\python.exe evaluate_genie.py --pilot --run-dir eval-results\pilot-rescored
```

After a successful, instrumented rerun and an external provider-quota check,
run at least the first 25 original IDs:

```powershell
.\.venv\Scripts\python.exe evaluate_genie.py --full --quota-checked --pilot-results eval-results\pilot-rescored\results.json --run-dir eval-results\full-25
```

The baseline and targeted rerun are recorded, separate runs. The baseline
used 680,606 input tokens and 2,293 output tokens; the rerun used 505,539
input tokens and 1,021 output tokens. The latest combined state estimates
916,846 input tokens, 2,635 output tokens, 89 MCP calls, 92 model invocations,
36.31532 seconds average latency, and $0.2816413 paid-tier cost. Provider
HTTP request count remains unknown.