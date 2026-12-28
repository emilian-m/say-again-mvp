import { license, notices } from "./src/licenses.mjs";
export default {
  base: "/say-again-mvp/",
  publicDir: "../assets/branding",
  plugins: [notices],
  build: {
    license,
    rollupOptions: {
      output: {
        manualChunks: {
          charts: ["recharts"],
          react: ["react", "react-dom", "react-router-dom"],
        },
      },
    },
  },
};
