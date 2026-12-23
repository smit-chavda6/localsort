import { defineConfig, envField } from "astro/config";

// Everything is a plain file from our own address: no inline scripts, so vercel.json can forbid them.
export default defineConfig({
  site: "https://localsort.vercel.app",
  build: { inlineStylesheets: "never" },
  vite: { build: { assetsInlineLimit: 0 } },
  devToolbar: { enabled: false },
  // Set CONTACT_EMAIL where the site is built (Vercel: Settings, Environment Variables) to show it on the page.
  env: { schema: { CONTACT_EMAIL: envField.string({ context: "server", access: "public", optional: true }) } },
});
