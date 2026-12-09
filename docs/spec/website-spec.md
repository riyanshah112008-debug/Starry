# Website Redesign — Specification

Status: accepted · Owner: Starry project · Method: spec-kit (constitution →
spec → plan → tasks)

## Problem
The current site is functional but visually dated and has no theme choice.
For commercial use it needs a distinctive, scalable identity with a first-class
light mode and live product signals.

## Requirements

### R1 — Dual theme system
- **Dark (default):** deep dark-blue base with a dark-blue → light-blue
  gradient identity (hero washes, accent gradients, glows).
- **Light:** white base with a white → orange gradient identity.
- A visible toggle in the site header; the choice persists in
  `localStorage` (`starry-theme`); first visit honours
  `prefers-color-scheme`; no flash of the wrong theme (applied before first
  paint); `<meta name="theme-color">` follows the active theme.
- All colours flow through design tokens; no page-specific hardcoded hues in
  new code.

### R2 — Live product signals
- The landing page shows real, public status from `/api/status`
  (operational / booting / degraded). No secrets in the payload; failure to
  fetch degrades to an honest "status unavailable" state.

### R3 — Commercial-grade landing architecture (Mobbin-style patterns)
- Sticky header with blur, hero with product preview, trust strip, feature
  grid linking real workspaces, architecture split section, FAQ accordion,
  CTA panel, footer.
- Animations: subtle reveals, hover lifts, gradient motion — all disabled
  under `prefers-reduced-motion`.

### R4 — Preserve working contracts
- All existing element contracts used by `landing.js` are kept (auth panel,
  nav drawer, FAQ, year). Dashboard pages keep functioning; the shared design
  system keeps its test-enforced selectors.
- Policy suites (DOM policy, URL policy, ambient removal) stay green.

## Acceptance criteria
- [ ] Toggle switches dark ⇄ light; reload keeps the choice.
- [ ] Dark identity is dark blue → light blue; light identity is white →
      orange; both read from tokens.
- [ ] `/api/status` drives a live status line with graceful degradation.
- [ ] `npm test` passes in full, including new `websiteRedesign` suite.
- [ ] No banned DOM sinks in any new/changed public JS.

## Out of scope (later PRs)
Dashboard-page-by-page migration onto the refreshed tokens; pricing page;
billing integration UI.
