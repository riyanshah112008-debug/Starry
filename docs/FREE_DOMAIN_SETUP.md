# Website address: `https://starry-3n9.pages.dev` (Cloudflare Pages)

Starry's clean public address is a **free Cloudflare Pages subdomain** — the
live project is **`https://starry-3n9.pages.dev`** (project name `starry`).
Cloudflare serves the static website from `public/` and proxies the
live-backend routes to Render, so visitors see the clean URL everywhere while
all logic, sessions and secrets stay on Render.

## How it works

Cloudflare Pages hosts the static files; the dashboard needs its API (Discord
OAuth, HttpOnly sessions, dashboard controls) which lives on Render. This repo
ships a Pages Function that splits the traffic:

- `functions/[[path]].js` — routing is explicit:
  - `/auth/*`, `/api/*`, `/verify/*`, `/vote`, `/setup`, `/health`, `/ping`
    are proxied to the hardcoded Render origin
    `https://starry-il8g.onrender.com` (path, query, method, headers, body).
    The target is a constant, so the proxy cannot be abused as an open relay.
  - **everything else — including `/` and every static asset — is served from
    the Pages asset store (`env.ASSETS.fetch`)**. This is deliberate: a
    catch-all proxy would swallow the landing page behind the backend's login
    challenge.
- The proxy sends the visitor's host in `X-Forwarded-Host`, and the backend
  (`src/utils/browserSession.js` + the `/auth/status` redirect-host check)
  accepts it — without it, every login/mutation would fail the Origin-vs-Host
  comparison and the status page would show a false `redirectUriMismatch`.
- The Pages subdomains are trusted by default in both runtimes
  (`src/utils/dashboardOrigins.js` +
  `starry/policies/dashboard_origins.py`).
- `tests/pagesProxy.test.js` pins the split routing, the hardcoded target and
  the header forwarding so a future edit cannot reintroduce the catch-all.

## One-time setup checklist (your accounts)

1. **Pages project** — Cloudflare dashboard → Workers & Pages → Pages →
   Connect to Git → repo `riyanshah112008-debug/Starry`:
   - Project name: `starry` (gives `starry-3n9.pages.dev`) — a project named
     `starrybot` would give the cleaner `starrybot.pages.dev` if recreated.
   - Production branch: `main`
   - Framework preset: `None`
   - Build command: `exit 0` (or empty)
   - Build output directory: `public`
   - Cloudflare picks up `functions/[[path]].js` automatically (advanced mode).
   - **Never** create a *Workers* build for this repo — only the Pages project.
2. **Discord Developer Portal** → your application → OAuth2 → Redirects: add
   `https://starry-3n9.pages.dev/auth/callback`
3. **Render** → Environment (add/update):
   - `CUSTOM_DOMAIN = https://starry-3n9.pages.dev`
   - `DISCORD_REDIRECT_URI = https://starry-3n9.pages.dev/auth/callback`
   (`FRONTEND_URL` / `PUBLIC_URL` are not required — the code derives the
   public base from `CUSTOM_DOMAIN` and `RENDER_EXTERNAL_URL`. Render's
   "Custom Domains" section stays empty — the proxy reaches Render through its
   normal URL.)
4. **Cloudflare Turnstile** → your widget → Hostnames: add
   `starry-3n9.pages.dev` (login verification validates the hostname; without
   this step sign-in is rejected). Keep `starry-il8g.onrender.com` in the list
   too if the Render origin is ever used directly. For an **invisible** check,
   set the widget mode to **Invisible** — the sign-in page already waits for
   the token before enabling the continue button, so no code change is needed.

## Verify

- Open `https://starry-3n9.pages.dev` — the landing page renders from Pages
  (no login redirect) and the address bar stays on the pages.dev origin
  through Discord sign-in.
- `https://starry-3n9.pages.dev/health` returns `{"status":"ok",...}`.
- `https://starry-3n9.pages.dev/auth/status` returns
  `"redirectUriMismatch": false` once step 2/3 are done.

## Notes and fallbacks

- The Render origin keeps working in parallel; both origins share the same
  backend but sessions are scoped per-origin (normal cookie behavior).
- Optional upgrade later: attach a custom domain (e.g. via DigitalPlat
  FreeDomain + Hurricane Electric DNS) directly to the Render service and set
  the env vars above to that domain — the Pages proxy is not required for
  that path.
- If Cloudflare Pages Functions request limits (100,000/day on the free plan)
  ever become a constraint, move to the custom-domain-on-Render path above.

## History

- `starrybot.is-a.dev` was abandoned: is-a.dev requires a GitHub PR from the
  owner account and its Terms of Service reject AI-assisted registration PRs.
- `starrybot.us.kg` / `starrybot.dpdns.org` (DigitalPlat FreeDomain) were
  explored but us.kg registration was unavailable on the dashboard and the
  PSL endings complicate DNS hosting; the Pages subdomain needed no
  registration at all.
- `starrybot.pages.dev` was claimed first but the project was deleted during
  dashboard cleanup; the recreated project took the name `starry`, so the
  live entry is `starry-3n9.pages.dev`. Both subdomains stay in the trusted
  origin defaults so either project name works.
