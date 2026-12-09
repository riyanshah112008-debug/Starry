# Post-Quantum TLS for the Starry website (Cloudflare)

## What is and is not possible

**HTTPS cannot be replaced.** Every browser only speaks TLS; there is no
browser-supported replacement for it, quantum or otherwise. Any setup that
disabled HTTPS would make the site unreachable (and Chrome/Firefox flag it
insecure). So the goal is not "instead of HTTPS" — it is **HTTPS hardened
with post-quantum key agreement**, which is a real, deployable thing today.

## The actual quantum-safe layer: Cloudflare post-quantum TLS

Cloudflare supports **hybrid post-quantum key agreement (X25519MLKEM768)** on
TLS 1.3 connections. The connection uses both a classical key exchange
(X25519) and a post-quantum KEM (ML-KEM-768, standardized as FIPS 203). An
attacker who later breaks the classical exchange with a quantum computer
still cannot recover the session keys. Browsers negotiate it automatically
when available; Chrome and Firefox already ship ML-KEM support.

### Enable it (account/dashboard, no code change)

1. Put `starry-il8g.onrender.com` (or your custom domain) behind Cloudflare
   (orange-cloud proxied DNS record).
2. In the Cloudflare dashboard: **SSL/TLS → Edge Certificates** → enable
   **Post-Quantum** key agreement (or via API: patch the zone setting
   `tls_1_3` with post-quantum enabled — see Cloudflare docs "Post-quantum
   cryptography" under SSL/TLS).
3. Set SSL/TLS mode to **Full (strict)** so the edge→Render hop is also
   TLS-verified against Render's certificate.
4. Verify: `curl -sI https://your-domain -H "User-Agent: modern"` and check
   the connection reports TLS 1.3 + X25519MLKEM768 (Cloudflare's radar page
   also shows your zone's PQC coverage).

### What the application does

- TLS is terminated twice: browser → Cloudflare edge (post-quantum hybrid),
  edge → Render (classical TLS; Render's ingress does not yet offer PQC, so
  that hop is protected by the classical handshake plus Cloudflare's
  Authenticated Origin Pulls if enabled).
- `starry/policies/security_headers.py` sends HSTS (`max-age=31536000`) on
  HTTPS requests so browsers pin TLS for a year.
- The OAuth callback URL allow-list, session cookies (`Secure`, `HttpOnly`,
  `SameSite`), and Turnstile verification are unchanged and remain mandatory.

## Application-layer cryptography

Session/token encryption at rest already uses AES-256-GCM
(`starry/security/encryption.py`, `cryptography` library, AEAD with random
nonces). AES-256 is considered quantum-resistant at the key-recovery level
(Grover's algorithm halves effective strength to ~128 bits, still safe), so
no app-layer change is needed for symmetric crypto. If a PQC KEM
(ML-KEM-768) is ever added for client↔API payload encryption, it will be
hybrid with X25519 and gated behind tests — never replacing TLS.

## Honest limitations

- The Cloudflare→Render hop is classical TLS until Render offers PQC.
- Client devices without ML-KEM support automatically fall back to classical
  X25519; the hybrid mode is an upgrade, not a downgrade.
- None of this removes the need for HTTPS certificate management — Cloudflare
  issues edge certificates automatically; Render manages the origin cert.
