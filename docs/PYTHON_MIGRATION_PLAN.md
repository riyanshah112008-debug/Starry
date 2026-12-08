# Starry Python migration

## Status

**Phase 0 inventory is complete. Phase 1 runtime foundation is being introduced alongside the existing application. No production cutover has occurred.**

The current canonical application remains the Node.js implementation on the existing Render service. The Python runtime in this branch is a parallel foundation, not a replacement yet. The existing Dockerfile and Render blueprint are deliberately unchanged.

## Repository inventory (main branch baseline)

The recursive Git tree contained 374 tracked files:

| Extension / type | Count |
|---|---:|
| JavaScript | 275 |
| HTML | 32 |
| Python | 5 |
| JSON | 8 |
| CSS | 5 |
| YAML/YML | 5 |
| Shell scripts | 5 |
| Markdown | 7 |
| Images (GIF/JPG) | 22 |
| Other configuration / project files | 10 |

The JavaScript footprint includes the Discord gateway, command bundles and individual commands, event and feature modules, Mongoose models, web/API server, OAuth and Turnstile, Spotify, music/audio, automation, and browser dashboard code.

Existing Python files are not a completed port:
- app.py is a separate Flask experiment with in-memory records and a different Discord OAuth flow.
- app_test.py is mock-only and must never be used as a production authentication source.
- phone-db/sqlite_store.py is a local SQLite/outbox foundation, not the authoritative bot database.
- src/utils/streamResolver.py is a media resolver helper.
These components need integration review before reuse.

## Target architecture

- **Web/API:** FastAPI with explicit route modules and server-side authorization dependencies.
- **Discord gateway:** discord.py with explicit intents, slash/prefix command contracts, and modular Cogs/extensions.
- **Persistence:** a repository/service layer that initially adapts the existing MongoDB and JSON-backed domains. Database technology changes are separate from language migration.
- **Music:** a separately validated Lavalink/Wavelink adapter. Node Kazagumo/Shoukaku behavior is not assumed to have a drop-in Python equivalent.
- **Dashboard:** retain the current public assets initially; port its existing API contracts and authorization checks before changing browser behavior.
- **Operations:** one Render-hosted application, health/readiness endpoints, structured redacted logging, graceful shutdown, and secret-only environment configuration.

## Migration phases

### Phase 0 — inventory and contract capture
- Enumerate all tracked source files and dependencies.
- Map Discord command names, options, permissions, component custom IDs, event handlers, and module initializers.
- Map HTTP routes, request/response shapes, session cookies, OAuth grants, CSRF/origin rules, and guild ownership checks.
- Map MongoDB models, inline schemas, queries, indexes, JSON stores, and transaction assumptions.
- Record the current test suites and production smoke-test cases.

### Phase 1 — Python runtime foundation
- Add starry_py package, validated settings, FastAPI app shell, and Discord gateway host.
- Add an isolated Python test suite and Python CI job.
- Add a staging-only Dockerfile.python.
- Continue serving existing public assets while feature/API parity is unimplemented.
- Do not change Render's dockerfilePath, environment variable names, or production service.

### Phase 2 — web and identity parity
- Port Discord OAuth state and callback handling with strict redirect allowlists and one-time state/grants.
- Port Cloudflare Turnstile server verification and replay protection.
- Port sessions, CSRF, security headers, rate limits, CORS/origin validation, and secure cookie behavior.
- Port dashboard routes in groups, preserving response contracts and per-guild authorization.
- Add tests for BOLA/IDOR, XSS, CSRF, injection, malformed payloads, replay, and rate-limit bypasses.

### Phase 3 — bot and data parity
- Port command/event contracts into Python Cogs/extensions.
- Preserve required Discord intents, permissions, cooldowns, ephemeral response semantics, persistent views, and interaction lifetime behavior.
- Port models and business logic through repositories, retaining compatible data schemas.
- Use shadow reads and comparison tests before any write-path switch.
- Preserve multi-bot behavior and shared settings contracts.

### Phase 4 — music and external integrations
- Validate Wavelink/Lavalink node lifecycle, search and source extraction, Spotify URI metadata, queue semantics, filters/EQ, 24/7 voice behavior, reconnects, and audio quality.
- Port Spotify OAuth account connection separately from playback.
- Port Gemini, payment, translation, Firebase relay, and other outbound API clients with bounded timeouts and secret hygiene.

### Phase 5 — parity, staging, and cutover
- Run the legacy JavaScript suites and Python suites throughout migration.
- Add contract tests that compare old and new JSON responses and permission decisions.
- Build and boot the Python Docker image in CI.
- Test staging OAuth, guild authorization, bot gateway, DB, dashboard actions, and music.
- Keep production on the existing image until all required parity gates pass.
- Cut over only with a documented rollback path and explicit verification of Render environment configuration.

## Non-negotiable migration rules

1. Do not delete or disable the Node.js implementation until each feature has a verified Python replacement.
2. Do not replace working OAuth with the older Flask experiment or mock authentication.
3. Do not expose tokens, OAuth secrets, database URIs, Firebase credentials, or exception details through API responses/logs.
4. Do not change live MongoDB data, Firestore configuration, or hosting secrets as part of code translation.
5. Do not report a feature as migrated because a placeholder route or button exists.
6. Do not cut over merely because the Python health endpoint returns HTTP 200. A healthy web process is not proof that Discord, database, OAuth, dashboard, or music features are healthy.
7. Every migration slice must include tests and a rollback-safe path.

## Current Python ports

The Python branch now contains a staged HTTP identity foundation and isolated regression tests:

- **Runtime:** Python 3.12 package, FastAPI app lifecycle, health/readiness endpoints, opt-in `discord.py` gateway shell, opt-in async MongoDB connection, and unchanged `public/` browser assets.
- **MongoDB:** async PyMongo adapter with explicit database selection, ping-before-use, safe collection-name validation, and explicit collection bindings for existing OAuth/session models.
- **Sessions and encryption:** SHA-256 hashed bearer tokens, 30-day rolling session expiry, atomic delete, concurrent logout cache invalidation, and AES-256-GCM compatibility with the existing v1 nonce/tag/ciphertext wire format.
- **OAuth and Turnstile:** hashed 10-minute OAuth state grants, atomic single-use state consumption, hashed 60-second handoff codes, Cloudflare Siteverify validation, hostname/action enforcement, and hashed five-minute replay claims.
- **Discord OAuth client:** authorization URL with the existing identify/guilds/email scopes, authorization-code exchange, profile and guild fetch, and owner/Admin/Manage Server guild filtering.
- **FastAPI auth routes:** status, GET/POST login challenge, callback, handoff exchange, authenticated user, logout, and vote redirect. The routes are wired into the app; Mongo and bot gateway integration remain explicitly opt-in.
- **Dashboard guild list:** `/api/guilds` refreshes the Discord OAuth refresh token, fetches the current guild list, filters by owner/Admin/Manage Server permissions, returns bot presence and invite URL metadata, and persists the updated encrypted refresh token and guild snapshot.
- **Web edge controls:** exact HTTPS/loopback-only CORS origin validation for known Firebase/Render/custom origins, strict Discord callback host/path validation, canonical Host validation for Turnstile, no-store auth responses, CSP and other challenge headers, bounded form and handoff parsing, rate limiting, secure state-cookie clearing, secret-safe settings representation, invisible Turnstile widget mode, and Cloudflare `CF-Connecting-IP` handling only when the Render proxy flag is enabled.
- **Policy parity:** Discord snowflake validation, reply mention suppression, premium audio bitrate caps, exact origin normalization, premium order owner/admin authorization, and executable command guard.
- **Audit trail:** per-guild `/api/guild/{id}/audit` API with session authentication, owner/Admin/Manage Server checks, exact guild-scoped query filters, newest-first ordering, capped pagination, whitelisted actor fields, recursive secret redaction, and fail-soft audit writes. Route tests cover unauthenticated access, member denial, authorized access, cross-guild isolation, and redacted responses.
- **Welcome settings:** Python `/api/guild/{id}/welcome` read/write APIs preserve existing field names/defaults, enforce owner/Admin/Manage Server access, require Starry to be connected to the target guild, validate destination text channels and send/embed permissions, bound text/URL/color inputs, write to the Mongoose-compatible `welcomesettings` collection, and append redacted audit events.
- **Guild dashboard overview:** Python `/api/guild/{id}` returns the existing guild metadata, channels, roles, merged `ServerSettings` defaults and premium registry entitlement. The settings serializer drops unknown schema fields and all credential-like keys, including the legacy `premium.customBotToken`, before producing the dashboard response.
- **Server settings writes:** strict, allowlisted POST `/api/guild/{id}/settings` validation covers nested booleans, enumerations, numeric ranges, IANA timezones, hex/URL values and target-guild role/channel ownership. MongoDB updates use dotted `$set` paths to avoid replacing unrelated nested settings. Premium entitlement and bot-token fields are not writable through this endpoint. Writes are audited and responses are serialized through the credential-safe settings adapter.
- **Scheduled events:** Python GET/POST/DELETE `/api/guild/{id}/events` uses Discord scheduled-event REST methods, the Manage Events permission, validated future timezone-aware windows (maximum one year ahead), voice-channel or external-location validation, per-IP action limits, guild-scoped event lookup, and audit events. The Discord gateway requests the scheduled-events intent.
- **Leveling and economy dashboards:** Python GET `/api/guild/{id}/leveling` aggregates the existing `levelusers` collection and produces a top-10 XP leaderboard; POST `/api/guild/{id}/leveling/settings` validates and persists partial LevelSettings updates, channel and role selections, reward hierarchy, message XP/cooldown bounds, and level-up card fields, then audits changes. GET `/api/guild/{id}/economy` reads aggregate totals and a top-10 credits leaderboard from the existing `users` collection.
- **Embed Studio:** authenticated POST `/api/guild/{id}/embed/send` validates guild-owned text destinations, text lengths, URLs, colors and combined embed limits; checks the bot's Send Messages/Embed Links permissions; sends embeds with mass-mention parsing disabled; applies stored embed theme defaults; and writes an audit event.
- **Moderation actions:** authenticated POST `/api/guild/{id}/mod/action` supports kick, ban, unban, timeout, role add/remove and nickname changes with action-specific bot permissions, member/role hierarchy checks, owner protection, bounded reason/nickname input, 1–40,320 minute timeout limits, safe Discord error mapping and audit events.
- **Command catalogue:** authenticated GET `/api/guild/{id}/commands` merges the currently registered Python application-command tree and registered prefix-command collection, de-duplicates by name, applies safe display-length bounds, sorts results and enforces server owner/Admin/Manage Server access. It does not invent placeholder commands; unported Node.js commands are not shown as available.
- **Premium and orders:** GET `/api/premium/tiers` preserves the €10/€50/€120/€800 catalogue; POST `/api/premium/checkout` remains disabled with HTTP 503 until a real payment provider and signed webhook are configured; GET `/api/premium/order/{order_id}` enforces owner/guild-manager access; GET `/api/admin/orders` is restricted to configured bot owners with status validation. Order serializers omit internal payment-detail objects and credential-like fields; no payment or entitlement mutation is exposed.
- **Spotify account OAuth:** GET `/api/spotify/login` requires an authenticated Discord session and creates a random, hashed, 10-minute state bound to that Discord user and callback URL. GET `/api/spotify/callback` consumes state once, exchanges the code with Spotify, retrieves the profile, encrypts access/refresh tokens with the existing AES-GCM key, and removes any legacy plaintext token columns during relink. OAuth scopes match the existing private/collaborative playlist, profile, top-items and library-read requirements. The endpoint is account linking only; it does not implement Spotify playback.
- **Tests and CI:** separate Python lint, pytest, compile and staging Docker image checks; existing Node.js syntax and deterministic test workflow remains unchanged.

The invisible Turnstile mode is selected for the site key in Cloudflare's Turnstile dashboard; the server renders the widget and validates its token, but cannot change the Cloudflare-side widget mode. The end-to-end Python OAuth test simulates Discord's authorization-code and refresh-token endpoints. It covers callback, one-time handoff exchange, authenticated user response, live guild refresh and filtering, rotated refresh-token persistence, replay rejection, and logout. This is a mock-backed integration test, not a live Discord login. The current CI run passed Python lint, all Python tests, Python compilation, staging Docker image build, Node.js syntax checks, and the existing deterministic regression suite.

## Current migration state

Phase 0 inventory is complete. Phase 1 runtime foundation is in place. Phase 2 has the core Discord identity/session/Turnstile routes and first live dashboard guild-list endpoint implemented with mock-backed integration coverage. The remaining dashboard feature APIs, Discord command/event system, Mongoose domain models and data access, multi-bot orchestration, music/Lavalink, Spotify account connection, payments and remaining integrations are not yet ported.

## Current limitations

- The `discord.py` gateway is only a host shell. None of the existing Starry commands, event handlers, persistent views, multi-bot workers or background feature modules are loaded in Python yet.
- FastAPI currently implements the authentication and basic identity routes, not the dashboard's full guild configuration, moderation, settings, support, tickets, giveaways, automod, audit, premium and music API surface.
- MongoDB auth collection adapters are wired only behind `STARRY_ENABLE_MONGO=true`. Production environment variables and live records have not been changed. Broader Mongoose schemas, indexes, query contracts and JSON-backed repositories remain to be ported.
- Music is not migrated. No Python Lavalink/Wavelink search, queue, Spotify metadata/playback, filters/EQ, 24/7 reconnect or audio-quality parity has been claimed.
- Spotify account OAuth, Gemini, Razorpay/payment, Firebase synchronization and other external integration workflows are not yet migrated.
- Browser HTML/CSS/JavaScript remains in place intentionally; Python replaces the server runtime and does not run inside a browser.
- Claude Code is not connected. CodeRabbit's GitHub status continues to show the manual OSS review as skipped; no CodeRabbit review has completed. Codacy reports 0 new issues on the latest PR analysis, and GitGuardian's latest scan found no secrets. CI and source-based checks are the current completed review gates.
- The Node.js production Dockerfile, Render blueprint, secrets, database state and live service remain unchanged. No deployment or cutover has occurred.
