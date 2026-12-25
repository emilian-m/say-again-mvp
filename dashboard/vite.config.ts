export default {
  base: "/say-again-mvp/",
  publicDir: "../assets/branding",
  build: {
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
