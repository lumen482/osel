import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";

// OSEL_SITE / OSEL_BASE are set by the Pages workflow (e.g. https://org.github.io + /osel/).
// For a custom domain, OSEL_BASE is "/" (the default).
const site = process.env.OSEL_SITE || "https://osel.example";
const base = process.env.OSEL_BASE || "/";
// MkDocs writes its own sitemap for /docs/; list it here so crawlers that read ours find it.
const docsSitemap = new URL(`${base.replace(/\/$/, "")}/docs/sitemap.xml`, site).href;

export default defineConfig({
  site,
  base,
  integrations: [sitemap({ customSitemaps: [docsSitemap] })],
  trailingSlash: "ignore",
});
