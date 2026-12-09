(() => {
"use strict";

// Retire the old Firebase Hosting website URL. It remains a compatibility
// entry point only. The canonical origin is same-origin when the site is
// served by its own domain (the Python runtime serves pages AND the API), and
// can be pinned explicitly for legacy-host redirects via
// window.STARRY_CANONICAL_ORIGIN (see docs/CUSTOM_DOMAIN_CLOUDFLARE.md).
// The Render origin stays only as the last-resort legacy redirect target.
const canonicalOrigin = window.STARRY_CANONICAL_ORIGIN || "https://starry-il8g.onrender.com";
const legacyHosts = new Set([
  "manager-bot-96c07.web.app",
  "manager-bot-96c07.firebaseapp.com"
]);
if (legacyHosts.has(location.hostname.toLowerCase())) {
  window.location.replace(canonicalOrigin + location.pathname + location.search + location.hash);
  return;
}

// Starry is served from one canonical Render origin. The browser session is
// an HttpOnly cookie; this bridge never reads, stores or attaches auth tokens.
const nativeFetch = window.fetch.bind(window);
const unsafeMethods = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const backendPath = path => path.startsWith("/api/") || path.startsWith("/auth/") ||
  path === "/setup" || path.startsWith("/verify") || path === "/vote" ||
  path === "/health" || path === "/ping";

function csrfCookieName() {
  return location.protocol === "https:" ? "__Host-starry_csrf" : "starry_csrf";
}

function readCsrfCookie() {
  const name = csrfCookieName();
  for (const part of document.cookie.split(";")) {
    const separator = part.indexOf("=");
    if (separator < 0 || part.slice(0, separator).trim() !== name) continue;
    try { return decodeURIComponent(part.slice(separator + 1).trim()); } catch (_) { return ""; }
  }
  return "";
}

// Remove bearer credentials saved by legacy builds. Preferences such as the
// selected server remain untouched; they are not authentication credentials.
for (const key of ["starry_dashboard_session", "starryboard_token"]) {
  try { localStorage.removeItem(key); } catch (_) {}
  try { sessionStorage.removeItem(key); } catch (_) {}
}

window.fetch = function(input, init = {}) {
  let rawUrl;
  try {
    rawUrl = typeof input === "string" ? input : (input instanceof URL ? input.href : input.url);
    const parsed = new URL(rawUrl, location.href);
    if (parsed.origin !== location.origin || !backendPath(parsed.pathname)) {
      return nativeFetch(input, init);
    }

    const requestMethod = String(init.method || (input instanceof Request ? input.method : "GET")).toUpperCase();
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    if (unsafeMethods.has(requestMethod)) {
      const csrf = readCsrfCookie();
      if (csrf) headers.set("X-CSRF-Token", csrf);
    }

    return nativeFetch(input, {
      ...init,
      headers,
      credentials: "same-origin",
      cache: init.cache || "no-store"
    });
  } catch (error) {
    return Promise.reject(error);
  }
};
})();
