import { defineConfig } from "vite";

// A classic script works from file: without fetching ES modules.
export default defineConfig({
  publicDir: false,
  build: {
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
