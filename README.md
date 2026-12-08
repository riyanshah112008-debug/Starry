# Starry — Discord Bot & Control Center

Starry is a Discord management bot with a web control center. **Render is the intended application host**: the same Node.js service serves the public website, dashboard pages, API routes, Discord OAuth callbacks, and the bot runtime.

## Deployment architecture

- **Render Web Service (Docker):** serves the website and dashboard and runs the Discord bot process.
- **MongoDB:** persistent application storage. Configure `MONGO_URI` in Render; do not rely on the container filesystem for durable data.
- **Cloudflare Turnstile:** protects Discord OAuth sign-in. Both Site Key and Secret Key are required; server-side Siteverify fails closed if they are missing or invalid.
- **Spotify OAuth:** account linking only. Register the exact Render callback URL `https://YOUR-RENDER-HOST/api/spotify/callback` in the Spotify Developer Dashboard and set `SPOTIFY_REDIRECT_URI`.
- **Firebase:** retained only for the optional phone-database relay and as a legacy-domain redirect. The old Firebase Hosting domains redirect visitors to the canonical Render website; Firebase is not a second website or dashboard origin.
- **Supabase:** not currently a production dependency. No production data is migrated to Supabase by this deployment.

## Render deployment

The root `render.yaml` is the Render Blueprint for the Docker web service. It declares the health endpoint, environment variables, graceful shutdown window, and automatic deployment **only after linked GitHub checks pass**.

1. In Render, connect the existing Starry service to this repository and the `main` branch. Do not create a second bot service while the existing bot is still running; two live services with the same Discord token can cause competing gateway sessions.
2. Before syncing a Blueprint, verify that its service identity matches the existing Render service. A Blueprint can create a new service if it does not match an existing resource.
3. Set the required secrets in the Render service's Environment page. Never commit secret values or paste them into chat.
4. Configure the Discord Developer Portal OAuth redirect URI to exactly match `DISCORD_REDIRECT_URI`.
5. Configure Cloudflare Turnstile for the Render hostname and set both Turnstile keys.
6. Set the Spotify callback URL to the exact `SPOTIFY_REDIRECT_URI`.
7. Deploy from `main` after CI passes. Check Render's deploy logs and confirm `/health` returns HTTP 200 before switching users to the new site.

Render Blueprint secret entries marked `sync: false` are prompted for when a Blueprint is first created. For an already-existing Render service, add any newly introduced variables manually in the Render Dashboard; changing the YAML does not automatically populate those secrets.

### Required Render environment

| Variable | Purpose |
|---|---|
| `DISCORD_TOKEN` | Primary Discord bot token |
| `MONGO_URI` | MongoDB connection string |
| `CLIENT_ID` | Discord application/client ID |
| `CLIENT_SECRET` | Discord OAuth client secret |
| `DISCORD_REDIRECT_URI` | Exact Discord OAuth callback URL on Render |
| `SESSION_ENCRYPTION_KEY` | Dedicated secret for encrypting stored OAuth credentials |
| `TURNSTILE_SITE_KEY` | Cloudflare Turnstile public site key |
| `TURNSTILE_SECRET_KEY` | Cloudflare Turnstile private server-side secret |

### Optional integrations

- `GEMINI_API_KEY`: AI features.
- `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`, `SPOTIFY_REDIRECT_URI`: Spotify account linking.
- `SPOTIFY_TOKEN_ENCRYPTION_KEY`: optional dedicated long-term key for Spotify tokens; otherwise Starry uses the required SESSION_ENCRYPTION_KEY. Keep the key stable or existing linked-account tokens cannot be decrypted.
- `SETUP_SECRET`: protected remote activation endpoint.
- `FIREBASE_PROJECT_ID`, `FIREBASE_SERVICE_ACCOUNT_JSON`: phone database relay only.
- `OWNER_ID` / `OWNER_IDS`: additional bot owner IDs.
- `VERIFY_URL`, `CUSTOM_DOMAIN`: optional verification/custom-domain routing.

The app may derive its public base URL from Render's `RENDER_EXTERNAL_URL`, but OAuth provider dashboards still need the exact callback URL registered. Keep all private keys in Render's environment settings.

## Availability warning

The Blueprint currently keeps the Free plan to avoid silently introducing hosting costs. Render Free web services spin down after 15 minutes without inbound traffic and can take about a minute to wake. Render explicitly positions Free services for testing and hobby use, not production. A Discord bot that must stay connected to the gateway and voice channels 24/7 cannot be guaranteed on this plan. Do not treat a successful HTTP health check as proof that the Discord gateway, music nodes, OAuth, or database are all healthy.

## Verification gates

Review the [20-point web security release gate](docs/20-point-security-audit.md). It records verified code controls separately from items that still need CI, staging, or provider-side evidence.

Before production cutover:

- GitHub Actions syntax and deterministic tests pass.
- Dependency and secret scans are clean.
- Codacy findings are retrieved and resolved or explicitly triaged.
- CodeRabbit review is completed against the current commit.
- Staging runtime checks cover OAuth, authorization/IDOR, XSS, injection, CSRF, CORS, rate limiting, Turnstile replay, and security headers.
- Render deploy logs are clean; `/health` returns 200; authenticated dashboard, server selection, feature actions, Spotify account linking, and bot gateway connection are smoke-tested.
- No production database migration or destructive test is performed without a backup and explicit approval.

## Local development

The project targets Node.js 22.12 or newer. Use a local `.env` file based on `.env.example`; never commit it. The Render Dockerfile is the deployment build definition.
