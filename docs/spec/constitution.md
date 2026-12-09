# Starry Engineering Constitution

Adopted from the spec-driven development methodology of
https://github.com/github/spec-kit — every project starts from a constitution
(non-negotiable invariants), a spec (what and why), a plan (how), and a task
list (traceable delivery). Specs live beside the code in `docs/spec/` so any
contributor or automated agent works from the same source of truth.

## Article 1 — Production safety is absolute
1. `main` is production. Render builds it. Never push to it directly; all
   work lands through reviewed PRs.
2. The currently deployed runtime (Node until the parity gates pass) must
   stay buildable and green at every commit.

## Article 2 — Parity before replacement
3. No Node behaviour may be deleted until its Python replacement passes
   parity tests that pin the behaviour verbatim, quirks included.
4. MongoDB is the source of truth. No destructive migrations, no in-memory
   stand-ins in production paths.

## Article 3 — Security is not optional
5. Authentication, Turnstile, permission checks, secret redaction and
   security response headers may never be disabled to make something work.
6. Secrets never appear in code, logs, test fixtures under secret-shaped
   names, or API responses.

## Article 4 — Evidence over claims
7. Test results are reported only from actual runs. A skipped suite is not a
   passing suite.
8. Known limitations are documented honestly (see `POST_QUANTUM_TLS.md`).

## Article 5 — Reviewable increments
9. Features land as focused PRs (roughly 5–10 files) with tests in the same
   change. Every PR states what to verify and what remains.

## Article 6 — Frontend integrity
10. Browser code stays browser-compatible. DOM writes go through
    `textContent` / `security-utils.js` sanitizers; no `innerHTML` with
    unreviewed input, no `document.write`, no `insertAdjacentHTML`.
11. The shared design system (`public/starry-design.css`) is the single
    source of visual truth; pages must load it and use its tokens.
