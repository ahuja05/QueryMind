import type {
  DatasetDetail,
  DatasetSummary,
  Health,
  QueryLog,
  QueryResult,
  RowsResult,
  Stats,
  User,
} from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const TOKEN_KEY = "qm_token";

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(API_URL + path, { ...init, headers });
  } catch {
    throw new ApiError(`Cannot reach the API at ${API_URL}. Is the backend running?`, 0);
  }

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    // Expired session: drop the token; useAuth() sends the user back to /login.
    if (res.status === 401 && token) setToken(null);
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d: { msg?: string }) => d.msg).join(", ")
      : detail || `Request failed (${res.status})`;
    throw new ApiError(message, res.status);
  }
  return data as T;
}

const json = (body: unknown) => JSON.stringify(body);

export const api = {
  register: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/register", { method: "POST", body: json({ email, password }) }),
  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", { method: "POST", body: json({ email, password }) }),
  me: () => request<User>("/api/auth/me"),
  health: () => request<Health>("/api/health"),
  stats: () => request<Stats>("/api/stats"),

  listDatasets: () => request<DatasetSummary[]>("/api/datasets"),
  getDataset: (id: number) => request<DatasetDetail>(`/api/datasets/${id}`),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DatasetDetail>("/api/datasets", { method: "POST", body: form });
  },
  rows: (id: number, limit = 100, offset = 0) =>
    request<RowsResult>(`/api/datasets/${id}/rows?limit=${limit}&offset=${offset}`),
  summary: (id: number) => request<{ summary: string | null }>(`/api/datasets/${id}/summary`, { method: "POST" }),
  reanalyze: (id: number) => request<DatasetDetail>(`/api/datasets/${id}/analyze`, { method: "POST" }),
  deleteDataset: (id: number) => request<{ ok: boolean }>(`/api/datasets/${id}`, { method: "DELETE" }),

  ask: (id: number, question: string) =>
    request<QueryResult>(`/api/datasets/${id}/ask`, { method: "POST", body: json({ question }) }),
  runSql: (id: number, sql: string) =>
    request<QueryResult>(`/api/datasets/${id}/sql`, { method: "POST", body: json({ sql }) }),
  history: (id: number) => request<QueryLog[]>(`/api/datasets/${id}/history`),
  feedback: (queryId: number, value: number) =>
    request<{ ok: boolean }>(`/api/queries/${queryId}/feedback`, { method: "POST", body: json({ value }) }),
};
