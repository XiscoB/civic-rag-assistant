// Modern two-state light/dark color-scheme toggle (syncs <meta name="color-scheme"> + localStorage)

const STORAGE_KEY = "color-scheme";

function getMeta() {
  return document.querySelector('meta[name="color-scheme"]');
}

function getSystemScheme() {
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function getStoredScheme() {
  try {
    const val = localStorage.getItem(STORAGE_KEY);
    return val === "light" || val === "dark" ? val : null;
  } catch {
    return null;
  }
}

function getRenderedScheme() {
  return getStoredScheme() ?? getSystemScheme();
}

function applyScheme(stored) {
  const meta = getMeta();
  if (meta) {
    meta.content = stored ?? "light dark";
  }
  const rendered = stored ?? getSystemScheme();
  document.documentElement.dataset.theme = rendered;
  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    const nextLabel = rendered === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro";
    btn.setAttribute("aria-label", nextLabel);
    btn.setAttribute("aria-pressed", String(rendered === "dark"));
    const labelSpan = btn.querySelector("[data-theme-label]");
    if (labelSpan) {
      labelSpan.textContent = rendered === "dark" ? "Claro" : "Oscuro";
    }
  });
}

function toggleScheme() {
  const target = getRenderedScheme() === "dark" ? "light" : "dark";
  const system = getSystemScheme();
  let nextStored = null;
  try {
    if (target === system) {
      localStorage.removeItem(STORAGE_KEY);
      nextStored = null;
    } else {
      localStorage.setItem(STORAGE_KEY, target);
      nextStored = target;
    }
  } catch {
    nextStored = target;
  }
  applyScheme(nextStored);
}

export function initThemeToggle() {
  applyScheme(getStoredScheme());

  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", toggleScheme);
  });

  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) {
      applyScheme(getStoredScheme());
    }
  });

  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (!getStoredScheme()) {
      applyScheme(null);
    }
  });
}
