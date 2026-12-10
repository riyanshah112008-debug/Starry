# Website address: `https://starrybot.pages.dev` (Cloudflare Pages)

Starry's clean public address is **`https://starrybot.pages.dev`** — a free
Cloudflare Pages subdomain that mirrors the Render app, so visitors see the
clean URL everywhere while all logic, sessions and secrets stay on Render.

## How it works

Cloudflare Pages can only serve static files, but the dashboard needs its API
(Discord OAuth, HttpOnly sessions, dashboard controls). This repo therefore
ships a tiny Pages proxy:

- `functions/[[path]].js` — Cloudflare Pages Function that forwards **every**
  request to the hardcoded Render origin `https://starry-il8g.onrender.com`
  (path, query, method, headers, body) and streams the response back. The
  target is a constant, so the proxy cannot be abused as an open relay.
- The proxy sends the visitor's host in `X-Forwarded-Host`, and the backend
  (`src/utils/browserSession.js`) accepts it for the same-origin CSRF check —
  without it, every login/mutation would fail the Origin-vs-Host comparison.
- `https://starrybot.pages.dev` is trusted by default in both runtimes
  (`src/utils/dashboardOrigins.js` + `starry/policies/dashboard_origins.py`).

## One-time setup checklist (your accounts)

1. **Deploy the proxy on Pages** — Cloudflare dashboard → Workers & Pages →
   your `starrybot` project:
   - Settings → **Builds & deployments** → connect the GitHub repository
     (`riyanshah112008-debug/Starry`) with:
     - Production branch: `main` (deploy after merging the domain-wiring PR)
     - Framework preset: `None`
     - Build command: *(empty)*
     - Build output directory: `public`
   - Cloudflare picks up `functions/[[path]].js` automatically (advanced mode).
2. **Discord Developer Portal** → your application → OAuth2 → Redirects: add
   `https://starrybot.pages.dev/auth/callback`
3. **Render** → Environment (add/update):
   - `CUSTOM_DOMAIN = https://starrybot.pages.dev`
   - `DISCORD_REDIRECT_URI = https://starrybot.pages.dev/auth/callback`
   (`FRONTEND_URL` / `PUBLIC_URL` are not required — the code derives the
   public base from `CUSTOM_DOMAIN` and `RENDER_EXTERNAL_URL`.)
4. **Cloudflare Turnstile** → your widget → Hostnames: add
   `starrybot.pages.dev` (login verification validates the hostname; without
   this step sign-in is rejected). Keep `starry-il8g.onrender.com` in the list
   too if the Render origin is ever used directly. For an **invisible** check,
   set the widget mode to **Invisible** — the sign-in page already waits for
   the token before enabling the continue button, so no code change is needed.

## Verify

- Open `https://starrybot.pages.dev` — the landing page renders and the
  address bar stays on `starrybot.pages.dev` through Discord sign-in.
- `https://starrybot.pages.dev/health` returns `{"status":"ok",...}`.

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
