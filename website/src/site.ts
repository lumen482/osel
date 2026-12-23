// Single place for every value that must be filled in before launch.
// Role-based addresses only — never personal contact details.
export const site = {
  name: "Open Source Engineering Lab",
  short: "OSEL",
  tagline: "Is the new model or prompt really better? Compare two evaluation runs question by question, see the uncertainty, and catch regressions in CI. Free and local.",
  github: "https://github.com/orridian",
  repo: "https://github.com/orridian/osel",
  // The docs site is built into /docs/ of this website (see .github/workflows/pages.yml).
  docs: "/docs/",
  email: {
    hello: "orridian.contact@gmail.com",
    security: "https://github.com/orridian/osel/security/advisories/new",
    conduct: "orridian.contact@gmail.com",
    privacy: "orridian.contact@gmail.com",
  },
  status: "alpha",
  version: "0.1.0a7",
  lastUpdated: "22 December 2026",
};

/** Prefix an internal path with the deploy base (e.g. "/osel/" on GitHub Pages). Idempotent. */
export function url(path: string): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  if (!path.startsWith("/") || (base && path.startsWith(base + "/"))) return path;
  return base + path;
}

export const nav = [
  { href: "/docs/", label: "Docs" },
  { href: "/projects", label: "Projects" },
  { href: "/roadmap", label: "Roadmap" },
  { href: "/community", label: "Community" },
  { href: "/blog", label: "Blog" },
  { href: "/about", label: "About" },
];
