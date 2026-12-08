import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Build plain HTML/CSS/JS files into web/out, so the site can be hosted as static files
  // (Azure Static Web Apps). All pages run in the browser and call the FastAPI backend.
  output: "export",
  trailingSlash: true, // /admin -> admin/index.html, which every static host serves
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
