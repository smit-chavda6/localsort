import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

// The review screen is served by LocalSort itself from 127.0.0.1/<secret>/ with a
// strict Content-Security-Policy, so: relative URLs, no inline scripts or data:
// URLs, and the output goes straight into the Python package.
export default defineConfig({
  plugins: [svelte()],
  base: "./",
  build: {
    outDir: "../localsort/web",
    emptyOutDir: true,
    assetsDir: "assets",
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
    cssCodeSplit: false,
    sourcemap: false,
    target: "es2022",
  },
});
