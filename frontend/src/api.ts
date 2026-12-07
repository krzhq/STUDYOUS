import { apiUrl, websocketUrl } from "./endpoints";

let token = "";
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
  const request = () =>
    fetch(apiUrl("/auth/refresh"), {
      method: "POST",
      credentials: "include",
    }).then(async (r) => {
      if (!r.ok) {
        if (r.status === 401) {
          token = "";
          return null;
        }
        // A temporary backend/DB outage is not an invalid refresh credential.
        throw new ApiError("connection_error", r.status);
      }
      const data = await r.json();
      token = data.access_token;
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
    timer: ReturnType<typeof setTimeout>,
    heartbeat: ReturnType<typeof setInterval>;
  async function connect() {
    try {
      const { ticket } = await post("/auth/socket-ticket");
      if (stopped) return;
      ws = new WebSocket(websocketUrl(ticket));
      ws.onmessage = (e) => onEvent(JSON.parse(e.data));
      ws.onopen = () => {
        gameSocket = ws || null;
        window.dispatchEvent(
          new CustomEvent("socket-state", { detail: { connected: true } }),
        );
        heartbeat = setInterval(() => {
          if (ws?.readyState === 1) ws.send("ping");
        }, 20000);
      };
      ws.onclose = () => {
        if (gameSocket === ws) gameSocket = null;
        if (!stopped)
          window.dispatchEvent(
            new CustomEvent("socket-state", { detail: { connected: false } }),
          );
        clearInterval(heartbeat);
        if (!stopped) timer = setTimeout(connect, 2500);
      };
      ws.onerror = () => ws?.close();
    } catch {
      if (!stopped) timer = setTimeout(connect, 5000);
    }
  }
  connect();
  return () => {
    stopped = true;
    clearTimeout(timer);
    clearInterval(heartbeat);
    ws?.close();
    if (gameSocket === ws) gameSocket = null;
  };
}
