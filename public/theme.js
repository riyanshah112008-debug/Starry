/* Starry theme switcher — dark (blue gradient) default, light (orange gradient).
 * Applied before first paint to avoid a theme flash. DOM writes are limited to
 * setAttribute / textContent (see docs/spec/constitution.md Article 6). */
(() => {
  "use strict";
  const STORAGE_KEY = "starry-theme";
  const DARK_COLOR = "#060a18";
  const LIGHT_COLOR = "#ffffff";

  function applyTheme(theme) {
    const root = document.documentElement;
    if (theme === "light") {
      root.setAttribute("data-theme", "light");
    } else {
      root.removeAttribute("data-theme");
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "light" ? LIGHT_COLOR : DARK_COLOR);
  }

  function storedTheme() {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") return saved;
    } catch (_) { /* storage can be blocked; fall through */ }
    return null;
  }

  function preferredTheme() {
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) {
      return "light";
    }
    return "dark";
  }

  function activeTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function refreshToggleButtons() {
    const theme = activeTheme();
    document.querySelectorAll("[data-theme-toggle]").forEach(button => {
      button.setAttribute("aria-pressed", String(theme === "light"));
      const label = button.querySelector(".theme-toggle-label");
      if (label) label.textContent = theme === "light" ? "Dark mode" : "Light mode";
      const icon = button.querySelector(".theme-toggle-icon");
      if (icon) icon.textContent = theme === "light" ? "\u263C" : "\u263E";
    });
  }

  applyTheme(storedTheme() || preferredTheme());

  function wire() {
    document.querySelectorAll("[data-theme-toggle]").forEach(button => {
      button.addEventListener("click", () => {
        const next = activeTheme() === "light" ? "dark" : "light";
        applyTheme(next);
        try {
          window.localStorage.setItem(STORAGE_KEY, next);
        } catch (_) { /* persistence is best-effort */ }
        refreshToggleButtons();
      });
    });
    refreshToggleButtons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wire);
  } else {
    wire();
  }
})();
