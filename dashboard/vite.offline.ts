import { license, notices } from "./src/licenses.mjs";
import { defineConfig } from "vite";

// A classic script works from file: without fetching ES modules.
export default defineConfig({
  publicDir: false,
  plugins: [notices],
  build: {
    license,
    outDir: "../.artifacts/offline",
    emptyOutDir: false,
    cssCodeSplit: false,
    rollupOptions: {
      input: "src/main.tsx",
      output: {
        format: "iife",
        inlineDynamicImports: true,
        entryFileNames: "dashboard.js",
        assetFileNames: "dashboard.[ext]",
      },
    },
  },
});
