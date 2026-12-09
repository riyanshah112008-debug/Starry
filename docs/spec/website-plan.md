# Website Redesign — Plan & Tasks

Implements `docs/spec/website-spec.md` under `docs/spec/constitution.md`.
Method: spec-kit — plan first, then a task list where every task maps to a
verifiable PR.

## Design decisions

### Theme tokens (single source: `public/starry-design.css`)
- Dark (default `:root`): `--bg #060a18`, surfaces `#0d1526/#13203a`,
  accent light blue `#4da3ff`, hero wash
  `radial/linear gradients from #0a1633 to #123a7a`, accent gradient
  `#1c4fd8 → #4da3ff → #7fd0ff`.
- Light (`html[data-theme="light"]`): `--bg #ffffff`, surfaces `#fff8f1/#fff1e0`,
  accent orange `#f07f1f`, hero wash `#ffffff → #fff4e6 → #ffe3c2`,
  accent gradient `#ff9a3d → #f07f1f → #ffbe7a`.
- Because existing rules reference the variables (including the
  `!important` background rules), redefining the tokens under
  `html[data-theme="light"]` re-themes every page without touching 27 HTML
  files. Hardcoded-color rules get appended variable-based overrides.

### Theme application
- `public/theme.js` runs in `<head>` without `defer`: reads
  `localStorage.starry-theme`, else `prefers-color-scheme`, sets
  `data-theme` on `<html>` before paint, updates `meta[name=theme-color]`,
  then wires all `[data-theme-toggle]` buttons (aria-pressed + label swap).
  DOM writes: `setAttribute`/`textContent` only.

### Live status
- `landing.js` fetches `/api/status` (same-origin; the Firebase bridge
  rewrites `/api/*` on the static host) and updates `#starry-live-status`
  via `textContent`; failures degrade honestly.

## Tasks
- [x] T1 Constitution + spec + plan (this change)
- [x] T2 Theme token layer + light theme in `starry-design.css`
- [x] T3 `theme.js` toggle + persistence + no-flash
- [x] T4 Landing: theme toggle control, live status element, version bumps
- [x] T5 Landing CSS: gradient identity + light-mode overrides
- [x] T6 Landing JS: live status fetch (textContent only)
- [x] T7 `tests/websiteRedesign.test.js` (contracts above) + runAll registration
- [ ] T8 (next PR) Migrate dashboard pages' hardcoded hues to tokens, batch by batch
- [ ] T9 (next PR) Pricing/premium page spec + build
- [ ] T10 (later) Motion polish pass after T8 (scroll reveals per section)

## Verification for this PR
- `node --test tests/websiteRedesign.test.js`
- `npm test` (full, 75+ suites)
- Python suites unchanged but re-run: `pytest`, `ruff`, `bandit`
