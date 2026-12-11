// Keep the persistent HttpOnly session on the frontend's own domain. Only auth
// crosses this small proxy; games/WebSocket/Storage still connect to Render.
export default async function authProxy(req, res) {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("Vary", "Cookie, Origin");
  const fail = (status, detail) => {
    res.statusCode = status;
    res.setHeader("Content-Type", "application/json");
    res.end(JSON.stringify({ detail }));
  };
  const path = new URL(req.url || "/", "http://internal").pathname.replace(/\/$/, "");
  if (!/^\/api\/auth\/(register|guest|login|refresh|restore|logout|me|socket-ticket)$/.test(path)) return fail(404, "not_found");
  const method = req.method || "GET";
  const allowed = path.endsWith("/me") ? ["GET", "PATCH"] : ["POST"];
  if (!allowed.includes(method)) {
    res.setHeader("Allow", allowed.join(", "));
    return fail(405, "method_not_allowed");
  }
  const protocol = req.headers["x-forwarded-proto"]?.split(",")[0] || (process.env.VERCEL ? "https" : "http");
  const ownOrigin = `${protocol}://${req.headers.host}`;
  if ((req.headers.origin && req.headers.origin !== ownOrigin) || req.headers["sec-fetch-site"] === "cross-site") return fail(403, "origin_denied");
  let backend;
  try {
    backend = new URL(process.env.BACKEND_URL || process.env.VITE_API_URL || "http://127.0.0.1:8000");
    if (!/^https?:$/.test(backend.protocol) || backend.username || backend.password || backend.search || backend.hash || !["", "/", "/api", "/api/"].includes(backend.pathname) || (process.env.VERCEL && backend.protocol !== "https:")) throw new Error();
    if (backend.origin === ownOrigin) throw new Error();
  } catch {
    return fail(503, "auth_proxy_unavailable");
  }
  const headers = new Headers({ Origin: ownOrigin });
  if (typeof req.headers.authorization === "string") headers.set("Authorization", req.headers.authorization);
  const cookie = (req.headers.cookie || "").split(/;\s*/).find(part => part.startsWith("studyous_refresh="));
  if (cookie) headers.set("Cookie", cookie);
  let body;
  try {
    if (!["GET", "HEAD"].includes(method)) {
      if (req.body !== undefined) body = typeof req.body === "object" && !Buffer.isBuffer(req.body) ? JSON.stringify(req.body) : req.body;
      else {
        const chunks = [];
        let size = 0;
        for await (const chunk of req) {
          size += Buffer.byteLength(chunk);
          if (size > 32768) return fail(413, "file_too_large");
          chunks.push(Buffer.from(chunk));
        }
        body = Buffer.concat(chunks);
      }
      if (Buffer.byteLength(body || "") > 32768) return fail(413, "file_too_large");
      if (body?.length) headers.set("Content-Type", "application/json");
    }
    const upstream = await fetch(new URL(path, backend.origin), {
      method, headers, body, redirect: "manual", signal: AbortSignal.timeout(55000),
    });
    if (upstream.status >= 300 && upstream.status < 400) return fail(503, "auth_proxy_unavailable");
    const cookies = upstream.headers.getSetCookie().filter(value => value.startsWith("studyous_refresh="))
      .map(value => value.replace(/;\s*Domain=[^;]*/ig, "").replace(/;\s*SameSite=[^;]*/ig, "; SameSite=Lax"));
    if (cookies.length) res.setHeader("Set-Cookie", cookies);
    res.statusCode = upstream.status;
    res.setHeader("Content-Type", upstream.headers.get("content-type") || "application/json");
    res.end(await upstream.text());
  } catch {
    if (!res.writableEnded) fail(503, "connection_error");
  }
}
