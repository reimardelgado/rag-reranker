/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// Admin panel served by the backend at /admin/ (backend/admin_api.py,
// create_admin_static_router): index.html at /admin/ and files at
// /admin/assets/. The API lives at /admin/v1 on the same origin.
const BACKEND = "http://localhost:8088";
// file:///D:/x -> D:/x (Windows), file:///home/x -> /home/x; no @types/node needed.
const widgetSrc = decodeURIComponent(new URL("../widget/src", import.meta.url).pathname).replace(/^\/([A-Za-z]:)/, "$1");

export default defineConfig({
  base: "/admin/",
  plugins: [preact()],
  resolve: {
    // The live preview renders the widget's own components (../widget/src).
    alias: { "@widget": widgetSrc },
    // One Preact for the admin and the widget sources it imports.
    dedupe: ["preact"],
  },
  build: {
    outDir: "dist",
    assetsDir: "assets",
    emptyOutDir: true,
    target: "es2020",
    // The panel CSP has no data: in font-src: fonts are always files.
    assetsInlineLimit: (file) => (/\.(woff2?|ttf|otf)$/i.test(file) ? false : undefined),
  },
  server: {
    fs: { allow: [".."] },
    proxy: { "/admin/v1": BACKEND, "/widget/v1": BACKEND },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});
