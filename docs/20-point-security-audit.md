# Starry — 20-point web security release gate

**Review date:** 4 December 2026  
**Scope:** public website, Discord OAuth, Control Center browser session, Spotify account linking, and Render-facing web routes.  
**Review type:** source-level review of the working branch. This is not a penetration-test certificate or a claim that production has passed.

## Status key

- **Implemented / awaiting CI:** code and regression tests have been added; the GitHub workflow must run on this commit.
- **Partial:** a control exists, but coverage or external verification remains.
- **Unverified:** no complete review or runtime evidence is available.
- **Not applicable:** the architecture does not use the control named by the checklist; equivalent protections still need review.

| # | Control | Current assessment | Evidence / remaining work |
|---:|---|---|---|
| 1 | SQL injection | Not applicable / NoSQL review unverified | Starry uses MongoDB/Mongoose rather than a SQL database. Mongo query/operator injection still requires a complete route and model audit. |
| 2 | XSS | Partial | Public DOM policy tests check unsafe HTML sinks and URL handling. Dynamic response rendering and browser-level testing remain required. |
| 3 | CSRF | Implemented / awaiting CI | Browser sessions use HttpOnly host-only cookies. Mutating requests require a matching CSRF cookie/header and same-origin Origin/Fetch Metadata checks. Dedicated unit tests are registered in the project test runner. |
| 4 | File upload validation | Unverified | Upload routes, MIME sniffing, size limits, malware handling, and storage isolation have not been exhaustively audited. |
| 5 | SSRF | Unverified | Outbound request destinations and redirect behavior need a complete review, especially for user-controlled media or integration URLs. |
| 6 | BOLA / IDOR | Partial | Guild authorization middleware and ownership checks exist. Every guild, payment, support, Spotify, and account endpoint still needs a route-by-route authorization matrix and adversarial tests. Spotify OAuth state is now opaque, hashed, short-lived, and bound to the initiating Discord user. |
| 7 | Rate limiting | Partial | API, mutating actions, Discord OAuth, and Spotify OAuth have rate limiters. Multi-instance behavior, trusted proxy/IP settings, and sensitive per-user quotas still need verification. |
| 8 | Password hashing | Not applicable | The public sign-in flow uses Discord OAuth; Starry does not issue or store local website passwords. |
| 9 | MFA | Delegated / not implemented by Starry | Starry does not operate its own MFA factor. Users authenticate through Discord; account MFA enforcement is controlled by Discord. |
| 10 | Server-side permissions | Partial | Protected guild actions use backend authorization and live Discord permission checks. Complete endpoint coverage and tests for missing/removed permissions remain. |
| 11 | RLS | Not applicable to current database | The application uses MongoDB, not Postgres row-level security. Equivalent per-user/per-guild authorization must be enforced in every server route; this remains a partial audit. |
| 12 | JWT secrets | Not applicable | The dashboard uses random opaque session tokens, not JWTs. Session tokens are hashed in MongoDB and delivered to the browser using HttpOnly cookies. |
| 13 | API keys and OAuth tokens | Partial | Secrets are expected in Render environment variables. Discord refresh credentials are encrypted by the server. Spotify access/refresh tokens now use AES-256-GCM encrypted fields, with a legacy-token migration path. Secret-manager configuration and repository secret scans still need confirmation. |
| 14 | No LocalStorage auth tokens | Implemented / awaiting CI | The active site no longer stores dashboard bearer tokens. Sessions are HttpOnly cookies; the old root-level LocalStorage auth pages/scripts were removed. Non-secret interface preferences may still use browser storage. |
| 15 | Default credentials | Unverified | No production credential audit or secret scan has been run. No credential values are included in this report. |
| 16 | CORS policy | Implemented / awaiting CI | Default authenticated dashboard origin is the canonical Render host. An explicit custom domain may be configured; old Firebase and preview origins are no longer trusted by default. |
| 17 | Webhook signatures | Partial / unverified | Top.gg webhook authentication uses a configured shared secret. The provider-specific signature contract and every other inbound webhook still need review. |
| 18 | Source maps | Unverified | Production artifact configuration and deployed .map exposure have not been tested. |
| 19 | Production logs | Partial | New Turnstile and Spotify OAuth failure logs record a stage and non-secret error metadata, not submitted tokens or OAuth secrets. The full production log stream still needs review. |
| 20 | Dependency health | Partial | GitHub Actions runs locked npm ci, JavaScript syntax checks, and deterministic tests. The unbounded latest Google GenAI dependency was pinned to the lockfile version. A current vulnerability/SCA scan and remediation report are still outstanding. |

## Release gates that remain

1. GitHub Actions must pass on the PR commit, including the new cookie/CSRF, Turnstile failure, Spotify OAuth state, and token-encryption suites.
2. A current dependency/SCA scan and secret scan must be run and reviewed.
3. Codacy findings and CodeRabbit review must be retrieved for this exact commit. Neither result is represented as completed by this source review.
4. A staging test must cover Discord OAuth, Turnstile Siteverify success/failure/replay, cross-origin CSRF rejection, server-level authorization, Spotify state replay/owner binding, and production response headers.
5. The Render service must be checked for its environment variables, exact Discord callback URL, Turnstile keys, database connectivity, and Spotify client configuration. Secret values must never be pasted into a PR or chat.
6. Before release, verify the canonical Render URL, /health, actual Discord sign-in, dashboard server selection, Spotify account linking, and bot Gateway connection against the deployed instance.

## Deployment constraint

The current Render Blueprint remains on the Free plan. A successful health check does not prove reliable 24/7 Discord Gateway or voice availability. A persistent paid plan or a different always-on host requires an explicit owner decision; this branch does not silently add cost or create a second bot service.

## AI review provenance

This branch was edited and reviewed using repository inspection and a repeated inspect → implement → add regression tests → inspect again workflow. No Claude Code, Codacy, CodeRabbit, or autonomous Ralph Loop execution is claimed unless an actual connected review or run appears on the PR. Use the PR review/check status as the source of truth.
