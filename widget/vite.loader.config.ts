import { defineConfig } from "vite";

// The loader is a framework-free IIFE published at
// /widget/v1/assets/widget.js (the backend serves dist/assets/ there).
export default defineConfig({
  build: {
    outDir: "dist/assets",
    emptyOutDir: false,
    target: "es2018",
    lib: {
      entry: "src/loader/loader.ts",
      formats: ["iife"],
      name: "AsistenteIberoLoader",
      fileName: () => "widget.js",
    },
  },
});
