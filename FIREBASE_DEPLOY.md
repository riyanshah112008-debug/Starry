# Starry legacy Firebase domain compatibility

Render is the **only canonical website and application host** for Starry:
- Public landing pages
- Discord OAuth and dashboard sessions
- Control Center pages and API routes
- Discord bot runtime

The legacy Firebase Hosting domains are retained temporarily as redirect-only entry points. The shared browser bridge redirects those old hostnames to the same path on:

`https://starry-il8g.onrender.com`

Do not configure Firebase Hosting as a second active website, do not set it as `FRONTEND_URL`, and do not add Firebase Hosting origins to the dashboard CORS allowlist.

Firebase remains an optional server-side phone-database relay integration. Its service-account key must stay in the Render environment and must never be embedded in browser JavaScript.

## OAuth and browser sessions

- Use Discord OAuth only through `/auth/login`.
- Cloudflare Turnstile is validated server-side before the Discord authorization redirect.
- Register `https://starry-il8g.onrender.com/auth/callback` in the Discord Developer Portal and set the exact same value in Render as `DISCORD_REDIRECT_URI`.
- The callback sets an HttpOnly, Secure, host-only session cookie on the Render origin.
- Dashboard writes use the same-origin CSRF token. The browser must not store dashboard bearer tokens in LocalStorage or SessionStorage.

## Hosting limitation

The Render Blueprint remains on the Free plan to avoid introducing unapproved hosting charges. Render Free services can spin down, so this configuration is not a guarantee of uninterrupted Discord Gateway or voice uptime. A paid persistent service requires explicit owner approval.
