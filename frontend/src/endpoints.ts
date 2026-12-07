const configured = (import.meta.env.VITE_API_URL || "")
  .trim()
  .replace(/\/+$/, "");
const backend = new URL(configured || location.origin);
if (
  !/^https?:$/.test(backend.protocol) ||
  backend.username ||
  backend.password ||
  backend.search ||
  backend.hash ||
  !["", "/", "/api"].includes(backend.pathname)
)
  throw new Error(
    "VITE_API_URL must be an HTTP(S) backend origin, optionally ending in /api",
  );

export const API_ORIGIN = backend.origin;
export const apiUrl = (path: string) =>
  `${/^\/?auth(?:\/|$)/.test(path) ? location.origin : API_ORIGIN}/api/${path.replace(/^\/+/, "")}`;
export function websocketUrl(ticket: string) {
  const url = new URL("/ws", API_ORIGIN);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.searchParams.set("ticket", ticket);
  return url.toString();
}
export const mediaUrl = (path: string) =>
  path.startsWith("/media/") ? API_ORIGIN + path : path;
