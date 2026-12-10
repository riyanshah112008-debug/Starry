# Your own Cloudflare domain for the Starry website (no more Render links)

Today the browser can show `starry-il8g.onrender.com` in two places: the
legacy Firebase-host redirect target and the Discord OAuth sign-in redirect.
This runbook removes both. Once done, visitors only ever see your domain.

**Chosen free domain: `starrybot.dpdns.org`** (registered free through DigitalPlat
FreeDomain with Cloudflare DNS — see `FREE_DOMAIN_SETUP.md`). Cloudflare hosts
the DNS with automatic TLS options, so this runbook applies to it with one
difference: skip step 1 (no purchase) and use `starrybot.dpdns.org` as the
record name. The origin is already trusted by default in both runtimes.

## How it works after this change

- The Python runtime (PR #224) serves **both** the website and the API from
  one origin, and `public/firebase-bridge.js` already sends every API call
  **same-origin** — so on your own domain, no Render URL is ever contacted by
  the browser.
- `DISCORD_REDIRECT_URI` controls where Discord sends the user after sign-in.
  Point it at your domain and the scary link disappears from the OAuth flow.
- `public/firebase-bridge.js` honours `window.STARRY_CANONICAL_ORIGIN` so the
  retired Firebase hosts redirect to your domain instead of Render.

## Step-by-step

1. **Get the domain on Cloudflare.** Buy it in Cloudflare Registrar
   (at-cost pricing), or move an existing domain's DNS to Cloudflare
   (Add site → follow the nameserver instructions).
2. **DNS record.** Add a proxied (orange-cloud) `CNAME` record:
   `@` → `starry-il8g.onrender.com` (and `www` → the same, if wanted).
   Cloudflare flattens CNAMEs at the apex. Render also supports adding the
   custom domain in its dashboard (Settings → Custom Domains) so it accepts
   the Host header.
3. **SSL/TLS.** Cloudflare: SSL/TLS mode **Full (strict)**. Edge certificate
   is issued automatically. Enable **Post-Quantum** key agreement
   (see `POST_QUANTUM_TLS.md`).
4. **Render environment variables** (Dashboard → your service → Environment):
   - `CUSTOM_DOMAIN = https://your-domain` (consumed by the trusted-origin
     policy in both runtimes)
   - `FRONTEND_URL = https://your-domain`
   - `PUBLIC_URL = https://your-domain`
   - `DISCORD_REDIRECT_URI = https://your-domain/auth/callback`
5. **Discord Developer Portal** → your application → OAuth2 → Redirects: add
   `https://your-domain/auth/callback` (keep the Render callback listed until
   the switch is verified, then remove it).
6. **Pin the canonical origin for legacy hosts.** Add one line to the site
   pages' `<head>` (or serve it from the runtime config):
   `<script>window.STARRY_CANONICAL_ORIGIN = "https://your-domain";</script>`
   before `firebase-bridge.js`. The retired Firebase hosts then send visitors
   to your domain, never to Render.
7. **Verify.**
   - Open `https://your-domain` — sign in with Discord; the address bar must
     never show `onrender.com`.
   - `curl -s https://your-domain/api/status` returns JSON served through
     Cloudflare (check `server: cloudflare` header).
   - Legacy check: `curl -sI https://manager-bot-96c07.web.app` redirects to
     your domain.

## Rollback

Remove the Render custom domain / point DNS back to the Render hostname and
restore the previous environment variable values. Render keeps its deploy
history, so the previous runtime configuration is recoverable at any time.
