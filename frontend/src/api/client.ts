import type { Corridor, CorridorQuery, Place, PlanInput, RoutePlan } from "../domain/types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("The network request failed. Check that the API is running.");
  }
  const payload = (await response.json().catch(() => ({}))) as { error?: string };
  if (!response.ok) {
    throw new ApiError(payload.error || `Request failed (${response.status}).`);
  }
  return payload as T;
}

export const api = {
  plan(input: PlanInput, signal?: AbortSignal): Promise<RoutePlan> {
    return request<RoutePlan>("/api/plan/", {
      method: "POST",
      body: JSON.stringify(input),
      signal,
    });
  },
  corridor(query: CorridorQuery, signal?: AbortSignal): Promise<Corridor> {
    return request<Corridor>("/api/corridor/", {
      method: "POST",
      body: JSON.stringify(query),
      signal,
    });
  },
  async geocode(query: string, signal?: AbortSignal): Promise<Place[]> {
    const params = new URLSearchParams({ q: query, limit: "5" });
    const payload = await request<{ results: Place[] }>(`/api/geocode/?${params.toString()}`, {
      method: "GET",
      signal,
    });
    return payload.results;
  },
};
