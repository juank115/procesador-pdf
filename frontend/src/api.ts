import type { AskResponse, Health, Sources } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...init?.headers } });
  } catch {
    throw new Error("No se pudo conectar con el servidor. Revisa tu conexión.");
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = body?.detail;
    const message = Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join(". ") : detail;
    throw new Error(message || `Error ${res.status}`);
  }
  return body as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  sources: () => request<Sources>("/api/sources"),
  ask: (pregunta: string, signal?: AbortSignal) =>
    request<AskResponse>("/api/ask", { method: "POST", body: JSON.stringify({ pregunta }), signal }),
};
