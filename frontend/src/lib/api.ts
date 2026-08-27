import type {
  ActivityEntry,
  AdhocResult,
  AdminMetrics,
  AdminUser,
  Cdm,
  CdmSummary,
  Dashboard,
  ModelInfo,
  OrbitTracks,
  Paginated,
  Prediction,
  Profile,
  Report,
  ReportSummary,
  User,
} from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

const ACCESS_KEY = "oocp.access";
const REFRESH_KEY = "oocp.refresh";

export class ApiError extends Error {
  status: number;
  fieldErrors: Record<string, string[]> | null;

  constructor(message: string, status: number, fieldErrors: Record<string, string[]> | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }

  /** Flatten field errors into something safe to drop straight into the UI. */
  get detail(): string {
    if (!this.fieldErrors) return this.message;
    const parts = Object.entries(this.fieldErrors).map(
      ([field, messages]) => `${field}: ${(messages as string[]).join(" ")}`,
    );
    return parts.length ? parts.join("\n") : this.message;
  }
}

// ---------------------------------------------------------------------------
// Token storage
// ---------------------------------------------------------------------------
// Guarded so nothing here explodes during server-side rendering, where there is
// no `window` and therefore no localStorage.

export const tokens = {
  access(): string | null {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(ACCESS_KEY);
  },
  refresh(): string | null {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string) {
    if (typeof window === "undefined") return;
    window.localStorage.setItem(ACCESS_KEY, access);
    if (refresh) window.localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    if (typeof window === "undefined") return;
    window.localStorage.removeItem(ACCESS_KEY);
    window.localStorage.removeItem(REFRESH_KEY);
  },
};

// ---------------------------------------------------------------------------
// Core request pipeline
// ---------------------------------------------------------------------------

async function parseError(response: Response): Promise<ApiError> {
  let message = response.statusText || "Request failed";
  let fieldErrors: Record<string, string[]> | null = null;

  try {
    const body = await response.json();
    // The backend wraps everything in { error: { message, status, errors } }.
    if (body?.error) {
      message = body.error.message ?? message;
      fieldErrors = body.error.errors ?? null;
    } else if (body?.detail) {
      message = body.detail;
    }
  } catch {
    // A non-JSON body (a proxy error page, say) leaves the status text as the
    // best available message.
  }

  return new ApiError(message, response.status, fieldErrors);
}

/** Refresh in flight, so N concurrent 401s trigger exactly one refresh call. */
let refreshInFlight: Promise<boolean> | null = null;

async function refreshAccessToken(): Promise<boolean> {
  const refresh = tokens.refresh();
  if (!refresh) return false;

  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch(`${API_URL}/auth/refresh/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh }),
        });
        if (!response.ok) {
          tokens.clear();
          return false;
        }
        const data = await response.json();
        // Refresh rotation is on server-side, so a new refresh token comes back
        // with the new access token and must replace the old one.
        tokens.set(data.access, data.refresh);
        return true;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }

  return refreshInFlight;
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  auth?: boolean;
}

async function request<T>(path: string, options: RequestOptions = {}, allowRetry = true): Promise<T> {
  const { body, auth = true, headers, ...rest } = options;

  const finalHeaders: Record<string, string> = {
    Accept: "application/json",
    ...((headers as Record<string, string>) ?? {}),
  };
  if (body !== undefined) finalHeaders["Content-Type"] = "application/json";

  const access = auth ? tokens.access() : null;
  if (access) finalHeaders.Authorization = `Bearer ${access}`;

  const response = await fetch(`${API_URL}${path}`, {
    ...rest,
    headers: finalHeaders,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.status === 401 && auth && allowRetry) {
    if (await refreshAccessToken()) {
      return request<T>(path, options, false);
    }
  }

  if (!response.ok) throw await parseError(response);
  if (response.status === 204 || response.status === 205) return undefined as T;

  return (await response.json()) as T;
}

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    search.set(key, String(value));
  }
  const encoded = search.toString();
  return encoded ? `?${encoded}` : "";
}

// ---------------------------------------------------------------------------
// Endpoints
// ---------------------------------------------------------------------------

export interface LoginResponse {
  access: string;
  refresh: string;
  user: User;
}

export interface RegisterPayload {
  email: string;
  password: string;
  password_confirm: string;
  first_name?: string;
  last_name?: string;
  organization?: string;
}

export const api = {
  // -- auth --
  async login(email: string, password: string): Promise<LoginResponse> {
    const data = await request<LoginResponse>(
      "/auth/login/",
      { method: "POST", body: { email, password }, auth: false },
      false,
    );
    tokens.set(data.access, data.refresh);
    return data;
  },

  async register(payload: RegisterPayload): Promise<LoginResponse> {
    const data = await request<LoginResponse>(
      "/auth/register/",
      { method: "POST", body: payload, auth: false },
      false,
    );
    tokens.set(data.access, data.refresh);
    return data;
  },

  async logout(): Promise<void> {
    const refresh = tokens.refresh();
    try {
      if (refresh) await request<void>("/auth/logout/", { method: "POST", body: { refresh } });
    } finally {
      // Local sign-out must succeed even if the blacklist call does not.
      tokens.clear();
    }
  },

  me: () => request<User>("/auth/me/"),
  updateMe: (payload: Partial<User>) =>
    request<User>("/auth/me/", { method: "PATCH", body: payload }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ detail: string }>("/auth/change-password/", {
      method: "POST",
      body: { current_password, new_password },
    }),

  // -- profile --
  profile: () => request<Profile>("/profile/"),
  updateProfile: (payload: Partial<Profile>) =>
    request<Profile>("/profile/", { method: "PATCH", body: payload }),

  // -- dashboard --
  dashboard: (days = 7) => request<Dashboard>(`/dashboard/${query({ days })}`),

  // -- CDMs --
  cdms: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<Paginated<CdmSummary>>(`/cdms/${query(params)}`),
  cdm: (id: number) => request<Cdm>(`/cdms/${id}/`),
  createCdm: (payload: Record<string, unknown>) =>
    request<Cdm>("/cdms/create/", { method: "POST", body: payload }),
  bulkCreateCdms: (payload: Record<string, unknown>[]) =>
    request<CdmSummary[]>("/cdms/bulk/", { method: "POST", body: payload }),
  deleteCdm: (id: number) => request<void>(`/cdms/${id}/`, { method: "DELETE" }),
  cdmCcsds: (id: number) => request<Record<string, unknown>>(`/cdms/${id}/ccsds/`),
  cdmVisualisation: (id: number) => request<OrbitTracks>(`/cdms/${id}/visualisation/`),
  predictCdm: (id: number) => request<Prediction>(`/cdms/${id}/predict/`, { method: "POST" }),

  // -- predictions --
  predictions: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<Paginated<Prediction>>(`/predictions/${query(params)}`),
  prediction: (id: number) => request<Prediction>(`/predictions/${id}/`),
  runPrediction: (payload: {
    cdm: number;
    monte_carlo_samples?: number;
    hard_body_radius_m?: number;
    save?: boolean;
  }) => request<Prediction>("/predictions/run/", { method: "POST", body: payload }),
  adhocPrediction: (payload: Record<string, unknown>) =>
    request<AdhocResult>("/predictions/adhoc/", { method: "POST", body: payload }),

  // -- reports --
  reports: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<Paginated<ReportSummary>>(`/reports/${query(params)}`),
  report: (id: number) => request<Report>(`/reports/${id}/`),
  createReport: (payload: Partial<Report> & { prediction_ids?: number[] }) =>
    request<Report>("/reports/", { method: "POST", body: payload }),
  updateReport: (id: number, payload: Partial<Report> & { prediction_ids?: number[] }) =>
    request<Report>(`/reports/${id}/`, { method: "PATCH", body: payload }),
  deleteReport: (id: number) => request<void>(`/reports/${id}/`, { method: "DELETE" }),
  exportReport: (id: number) => request<Record<string, unknown>>(`/reports/${id}/export/`),

  // -- model --
  modelInfo: () => request<ModelInfo>("/model/"),

  // -- admin --
  adminMetrics: () => request<AdminMetrics>("/admin/metrics/"),
  adminUsers: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<Paginated<AdminUser>>(`/admin/users/${query(params)}`),
  setUserRole: (id: number, payload: { role?: string; is_active?: boolean }) =>
    request<AdminUser>(`/admin/users/${id}/role/`, { method: "PATCH", body: payload }),
  activity: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<Paginated<ActivityEntry>>(`/admin/activity/${query(params)}`),
};
