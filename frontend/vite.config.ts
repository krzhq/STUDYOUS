import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import authProxy from "./api/auth/[...path].js";
const backend = process.env.BACKEND_URL || process.env.VITE_API_URL || "http://127.0.0.1:8000";
const proxy = {
  "/api": backend,
  "/media": backend,
  "/ws": { target: backend.replace(/^http/, "ws"), ws: true },
};
const installAuth = (server: any) => {
  server.middlewares.use((req: any, res: any, next: () => void) => {
    if (req.url?.startsWith("/api/auth/")) void authProxy(req, res);
    else next();
  });
};
export default defineConfig({
  plugins: [react(), {name:"studyous-auth-cookie",configureServer:installAuth,configurePreviewServer:installAuth}],
  server: {
    proxy,
  },
  preview: {proxy},
});
