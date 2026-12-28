/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// Chat app served by the backend: the frame lives at /widget/v1/frame and its
// files at /widget/v1/assets/. A relative base ("./") makes "./assets/x.js"
// resolve to /widget/v1/assets/x.js and keeps working behind a path prefix.
const BACKEND = "http://localhost:8088";

export default defineConfig({
  base: "./",
  plugins: [preact()],
  build: {
    outDir: "dist",
    assetsDir: "assets",
    emptyOutDir: true,
    target: "es2020",
  },
  server: {
    proxy: {
      "/widget/v1/config": BACKEND,
      "/widget/v1/session": BACKEND,
      "/widget/v1/chat": BACKEND,
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});
