# Registration runbook: `starrybot.dpdns.org`

Chosen free domain for the Starry dashboard. Provider: **DigitalPlat
FreeDomain** (<https://dash.domain.digitalplat.org/>) — free forever, normal
web dashboard, no GitHub PR, one domain per account. DNS is hosted on
**Cloudflare** (free plan); DigitalPlat only delegates the zone.

## Checklist

1. DigitalPlat account (GitHub sign-in recommended) — verify email.
2. Cloudflare: add site `starrybot.dpdns.org`, free plan, copy the two assigned
   nameservers.
3. DigitalPlat request: name `starrybot`, TLD `dpdns.org`, paste the two Cloudflare
   nameservers (hostnames only).
4. After approval + Cloudflare zone Active: Render → Custom Domains →
   `starrybot.dpdns.org` (CNAME `starrybot.dpdns.org` → `starry-il8g.onrender.com`,
   DNS-only first so Render can issue TLS).
5. Render env: `CUSTOM_DOMAIN` / `FRONTEND_URL` / `PUBLIC_URL` =
   `https://starrybot.dpdns.org`, `DISCORD_REDIRECT_URI` =
   `https://starrybot.dpdns.org/auth/callback`.
6. Discord Developer Portal → OAuth2 → add the same redirect.
7. Full walkthrough: [../FREE_DOMAIN_SETUP.md](../FREE_DOMAIN_SETUP.md).

## Why this name

`starrybot` keeps the brand the user wanted (`starrybot.com` is taken /
aftermarket-only). `dpdns.org` is a first-class DigitalPlat free TLD;
`starrybot.us.kg` remains a fallback if us.kg registrations reopen.

## Why not is-a.dev

is-a.dev registration requires a GitHub PR from the owner account, and its
Terms of Service explicitly reject AI-assisted registration PRs (risk of PR
closure and account blocking), which blocked the automated path. DigitalPlat
has no such restriction.
