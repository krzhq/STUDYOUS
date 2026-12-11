import { apiUrl, websocketUrl, API_ORIGIN } from "./endpoints";

let token = "";
let tokenVersion = 0;
let sessionUser: any = null;
let gameSocket: WebSocket | null = null;
export function sendGameInput(
  room_id: string,
  question_index: number,
  dx: number,
  dy: number,
  jump: boolean,
  seq: number,
  assist = false,
) {
  if (gameSocket?.readyState === WebSocket.OPEN) {
    gameSocket.send(
      JSON.stringify({
        type: "move",
        room_id,
        question_index,
        dx,
        dy,
        jump,
        seq,
        assist,
      }),
    );
    return true;
  }
  return false;
}
let refreshing: Promise<any> | null = null;
export function setToken(value: string) {
  token = value;
  tokenVersion++;
  if (!value) sessionUser = null;
}
export function setSession(data: { access_token: string; user: any }) {
  sessionUser = data.user;
  setToken(data.access_token);
}
export class ApiError extends Error {
  constructor(
    public code: string,
    public status: number,
  ) {
    super(code);
  }
}
export async function refresh() {
  const version = tokenVersion;
  const request = () =>
    fetch(apiUrl("/auth/refresh"), {
      method: "POST",
      credentials: "include",
      cache: "no-store",
      signal: AbortSignal.timeout(60000),
    }).then(async (r) => {
      if (version !== tokenVersion) return sessionUser;
      if (!r.ok) {
        if (r.status === 401) {
          // Migrate sessions created on Render before same-site auth was added,
          // or recover a missing cookie while this tab still has valid access.
          let access = token;
          if (!access && API_ORIGIN !== location.origin) {
            const legacy = await fetch(`${API_ORIGIN}/api/auth/refresh`, {
              method: "POST", credentials: "include", cache: "no-store",
              signal: AbortSignal.timeout(60000),
            });
            if (legacy.ok) access = (await legacy.json()).access_token;
            else if (legacy.status !== 401) throw new ApiError("connection_error", legacy.status);
          }
          if (access) {
            const restored = await fetch(apiUrl("/auth/restore"), {
              method: "POST", credentials: "include", cache: "no-store",
              headers: { Authorization: `Bearer ${access}` },
              signal: AbortSignal.timeout(60000),
            });
            if (version !== tokenVersion) return sessionUser;
            if (restored.ok) {
              const data = await restored.json();
              if (version !== tokenVersion) return sessionUser;
              token = data.access_token;
              sessionUser = data.user;
              return data.user;
            }
            if (restored.status !== 401) throw new ApiError("connection_error", restored.status);
          }
          if (version !== tokenVersion) return sessionUser;
          setToken("");
          return null;
        }
        // A temporary backend/DB outage is not an invalid refresh credential.
        throw new ApiError("connection_error", r.status);
      }
      const data = await r.json();
      if (version !== tokenVersion) return sessionUser;
      token = data.access_token;
      sessionUser = data.user;
      return data.user;
    });
  if (!refreshing)
    refreshing = (
      "locks" in navigator
        ? navigator.locks.request("studyous-refresh", request)
        : request()
    ).finally(() => {
      refreshing = null;
    });
  return refreshing;
}
export async function api(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<any> {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      ...options,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError("connection_error", 0);
  }
  if (
    response.status === 401 &&
    retry &&
    ![
      "/auth/login",
      "/auth/register",
      "/auth/refresh",
      "/auth/logout",
    ].includes(path)
  ) {
    if (await refresh()) return api(path, options, false);
    window.dispatchEvent(new Event("signed-out"));
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(
      typeof data.detail === "string" ? data.detail : "validation_error",
      response.status,
    );
  }
  return response.status === 204 ? null : response.json();
}
export const post = (path: string, body?: unknown) =>
  api(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
export function connectEvents(onEvent: (data: any) => void) {
  let ws: WebSocket | undefined,
    stopped = false,
    connecting = false,
    timer: ReturnType<typeof setTimeout>,
    watchdog: ReturnType<typeof setTimeout>,
    heartbeat: ReturnType<typeof setInterval>;
  async function connect() {
    if (stopped || connecting || ws) return;
    connecting = true;
    try {
      const { ticket } = await post("/auth/socket-ticket");
      if (stopped) return;
      const socket = new WebSocket(websocketUrl(ticket));
      ws = socket;
      socket.onmessage = (e) => {
        clearTimeout(watchdog);
        onEvent(JSON.parse(e.data));
      };
      socket.onopen = () => {
        if (stopped || ws !== socket) { socket.close(); return; }
        gameSocket = socket;
        window.dispatchEvent(
          new CustomEvent("socket-state", { detail: { connected: true } }),
        );
        heartbeat = setInterval(() => {
          if (socket.readyState === 1) socket.send("ping");
        }, 20000);
      };
      socket.onclose = () => {
        if (gameSocket === socket) gameSocket = null;
        if (ws !== socket) return;
        ws = undefined;
        if (!stopped)
          window.dispatchEvent(
            new CustomEvent("socket-state", { detail: { connected: false } }),
          );
        clearInterval(heartbeat);
        clearTimeout(watchdog);
        if (!stopped) timer = setTimeout(connect, 2500);
      };
      socket.onerror = () => socket.close();
    } catch {
      if (!stopped) timer = setTimeout(connect, 5000);
    } finally {
      connecting = false;
    }
  }
  const resume = () => {
    clearTimeout(watchdog);
    if (document.hidden || stopped) return;
    clearTimeout(timer);
    if (ws?.readyState === WebSocket.OPEN) {
      const socket = ws;
      socket.send("ping");
      watchdog = setTimeout(() => { if (ws === socket) socket.close(); }, 7000);
    } else if (!ws) void connect();
  };
  document.addEventListener("visibilitychange", resume);
  window.addEventListener("online", resume);
  window.addEventListener("pageshow", resume);
  connect();
  return () => {
    stopped = true;
    clearTimeout(timer);
    clearInterval(heartbeat);
    clearTimeout(watchdog);
    document.removeEventListener("visibilitychange", resume);
    window.removeEventListener("online", resume);
    window.removeEventListener("pageshow", resume);
    ws?.close();
    if (gameSocket === ws) gameSocket = null;
  };
}
