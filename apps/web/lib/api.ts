let csrfToken: string | null = null;

export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

type ApiOptions = RequestInit & { skipCsrf?: boolean };

/** Header the list endpoints use to expose the unpaginated total. */
export const TOTAL_COUNT_HEADER = "X-Total-Count";

async function request(
  path: string,
  options: ApiOptions = {},
): Promise<{ data: unknown; response: Response }> {
  const { skipCsrf, ...init } = options;
  const headers = new Headers(init.headers);
  const method = (init.method ?? "GET").toUpperCase();
  const isFormData =
    typeof FormData !== "undefined" && init.body instanceof FormData;

  if (init.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!skipCsrf && csrfToken && method !== "GET" && method !== "HEAD") {
    headers.set("X-CSRF-Token", csrfToken);
  }

  const response = await fetch(`/api${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null;
  }

  if (!response.ok) {
    const body = data as
      | { error?: { code?: string; message?: string; details?: unknown } }
      | null;
    const error = body?.error;

    if (
      response.status === 401 &&
      !path.startsWith("/auth/login") &&
      !path.startsWith("/auth/me")
    ) {
      setCsrfToken(null);
      if (typeof window !== "undefined" && window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }

    throw new ApiError(
      response.status,
      error?.code ?? "request_failed",
      error?.message ?? "请求失败，请稍后重试",
      error?.details,
    );
  }

  return { data, response };
}

export async function apiFetch<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const { data } = await request(path, options);
  return data as T;
}

/**
 * List endpoints keep returning a plain array; the unpaginated total travels in
 * the `X-Total-Count` header. `total` is null when the endpoint does not send it.
 */
export async function apiFetchWithTotal<T>(
  path: string,
  options: ApiOptions = {},
): Promise<{ items: T; total: number | null }> {
  const { data, response } = await request(path, options);
  const raw = response.headers.get(TOTAL_COUNT_HEADER);
  const total = raw === null || raw === "" ? null : Number(raw);
  return {
    items: data as T,
    total: total !== null && Number.isFinite(total) ? total : null,
  };
}
