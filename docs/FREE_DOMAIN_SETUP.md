# Free clean domain: `starrybot.dpdns.org` (15-minute setup)

Starry's free, professional-looking domain is **`https://starrybot.dpdns.org`** —
free forever via **DigitalPlat FreeDomain**, DNS hosted on **Cloudflare** (free
plan), pointing at the existing Render service. No purchase, no GitHub pull
request, no review queue.

> Why not `starrybot.is-a.dev`? is-a.dev requires a GitHub PR from the owner
> account, and its Terms of Service reject AI-assisted registration PRs, which
> made the automated path impossible. DigitalPlat uses a normal dashboard
> instead. (If `starrybot.dpdns.org` were ever taken, another DigitalPlat
> ending like `starrybot.qzz.io` works identically — just use that name
> everywhere below.)

## What YOU do (your accounts, ~10 minutes)

### Step 0 — Sign up on DigitalPlat

1. Open <https://dash.domain.digitalplat.org/> and register.
2. Signing in with your **GitHub account** is recommended (it speeds up
   verification). Confirm the verification email.

### Step 1 — Create the Cloudflare zone first

DigitalPlat delegates the domain to nameservers YOU provide, so Cloudflare
must exist before the request:

1. Sign up / log in at <https://dash.cloudflare.com> (free plan).
2. **Add a site** → enter `starrybot.dpdns.org` → Free plan.
3. Skip the record-scan page for now (we add the CNAME after Render knows the
   domain). Cloudflare shows **two nameservers**, e.g.
   `ada.ns.cloudflare.com` and `bob.ns.cloudflare.com`. Copy them.

### Step 2 — Request the domain on DigitalPlat

1. In the DigitalPlat dashboard open the domain request form.
2. Name: `starrybot` — TLD: `dpdns.org`.
3. Paste the **two Cloudflare nameservers** exactly (hostnames only — never an
   IP or a CNAME value).
4. Submit. Requests are usually auto-approved within minutes; watch the
   dashboard status. Cloudflare flips the zone to **Active** once delegation
   propagates.

## What changes in code

- `https://starrybot.dpdns.org` is already trusted by default in both runtimes
  (`src/utils/dashboardOrigins.js` + `starry/policies/dashboard_origins.py`),
  so CORS/cookie origin checks pass the moment DNS goes live. No code change
  needed for the origin itself.

## What YOU do after the domain is Active

### Step 3 — Add the custom domain on Render

1. Render dashboard → the Starry web service → **Settings → Custom Domains**.
2. Add `starrybot.dpdns.org`. Render asks for a CNAME:
   `starrybot.dpdns.org` → `starry-il8g.onrender.com`.
3. In Cloudflare → DNS → add record: type `CNAME`, name `starrybot`, target
   `starry-il8g.onrender.com`, **DNS-only (grey cloud) first** so Render can
   issue its TLS certificate. You can switch to Proxied (orange cloud) after
   the certificate shows Active in Render.

### Step 4 — Render environment variables

Set in Render → Environment (keep the Render origin until the domain resolves):

- `CUSTOM_DOMAIN = https://starrybot.dpdns.org`
- `FRONTEND_URL = https://starrybot.dpdns.org`
- `PUBLIC_URL = https://starrybot.dpdns.org`
- `DISCORD_REDIRECT_URI = https://starrybot.dpdns.org/auth/callback`

### Step 5 — Discord Developer Portal

Portal → your application → OAuth2 → Redirects: add
`https://starrybot.dpdns.org/auth/callback` (keep the Render callback until
`https://starrybot.dpdns.org` is verified working end-to-end).

### Step 6 (later, optional) — Pin the canonical origin in the pages

Do this only AFTER the domain resolves and serves the site:

```html
<script>window.STARRY_CANONICAL_ORIGIN = "https://starrybot.dpdns.org";</script>
```

then bump the `?v=` cache versions. Deliberately NOT before DNS resolves —
pinning early would hard-code an origin that does not exist yet.

## Verify

- Open `https://starrybot.dpdns.org` — sign in with Discord; the address bar
  should stay on `starrybot.dpdns.org` after the callback.
- Check `/health` returns `{"status":"ok",...}`.

## HTTPS on starrybot.dpdns.org

Render issues and auto-renews the TLS certificate for the custom domain once
the CNAME verifies (DNS-only mode). If you later enable Cloudflare proxying,
use **Full (strict)** SSL mode so Cloudflare validates Render's certificate.
