# Free clean domain: `starrybot.is-a.dev` (15-minute setup)

`starrybot.com` is already registered and listed on a domain aftermarket
(hundreds of dollars — not obtainable for free). The best free alternative is
**`https://starrybot.is-a.dev`** — verified available, looks professional, and
removes every visible Render link. This doc gets it live in one PR.

## Step 1 — Register the subdomain (GitHub PR, ~5 minutes)

1. Fork https://github.com/is-a-dev/register to your GitHub account.
2. In your fork, create a new file: `domains/starrybot.json`.
3. Paste exactly the contents of
   [`docs/domain-registration/starrybot.is-a.dev.json`](domain-registration/starrybot.is-a.dev.json)
   from this repository:

   ```json
   {
     "owner": {
       "username": "riyanshah112008-debug"
     },
     "records": {
       "CNAME": "starry-il8g.onrender.com"
     }
   }
   ```

4. Open a pull request to `is-a-dev/register` with the title
   `Register starrybot.is-a.dev`. Approval is usually within 1–2 days
   (a maintainer or bot reviews it; DNS goes live after merge).

## Step 2 — Accept the domain on Render

1. Render dashboard → your Starry service → **Settings → Custom Domains**.
2. Add `starrybot.is-a.dev`. Render verifies it via the CNAME above.

## Step 3 — Point the runtime at the clean origin

Render → Environment, add/update:

- `CUSTOM_DOMAIN = https://starrybot.is-a.dev`
- `FRONTEND_URL = https://starrybot.is-a.dev`
- `PUBLIC_URL = https://starrybot.is-a.dev`
- `DISCORD_REDIRECT_URI = https://starrybot.is-a.dev/auth/callback`

All four are consumed by the trusted-origin policies in both
runtimes (`src/utils/dashboardOrigins.js`,
`starry/policies/dashboard_origins.py`). The origin is additionally baked
into `DEFAULT_DASHBOARD_ORIGINS` in both runtimes, so it is already trusted
the moment DNS goes live — the env vars switch OAuth/canonical behaviour,
not trust.

## Step 4 — Discord Developer Portal

Application → OAuth2 → Redirects: add
`https://starrybot.is-a.dev/auth/callback` (keep the Render callback until
verified, then remove it).

## Step 5 — Pin the canonical origin for legacy visitors

Do this only AFTER the is-a.dev pull request is merged and DNS resolves
(before that the redirect target would not exist yet). Add one line to the
site pages' `<head>` before `firebase-bridge.js`:

```html
<script>window.STARRY_CANONICAL_ORIGIN = "https://starrybot.is-a.dev";</script>
```

The retired Firebase hosts then redirect visitors to the clean domain.

## Step 6 — Verify

- Open `https://starrybot.is-a.dev` — sign in with Discord; the address bar
  must never show `onrender.com`.
- `curl -s https://starrybot.is-a.dev/api/status` returns JSON.
- `curl -sI https://manager-bot-96c07.web.app` redirects to the new domain.

## HTTPS on is-a.dev

The `is-a.dev` zone is served through Cloudflare with wildcard TLS, so the
subdomain gets a valid certificate automatically. Render also issues its own
certificate for the custom domain once added in step 2.

## If you ever want the real `.com`

Cloudflare Registrar sells names at cost (~$10/yr; `.xyz`/`.site` first-year
promos are often ~$1–2). Any domain you acquire plugs in through the same
four environment variables in step 3 — no code changes needed
(see `CUSTOM_DOMAIN_CLOUDFLARE.md` for the full Cloudflare setup).
