import { NEXT_PUBLIC_API_BASE_URL } from "../config/env";
import { ApiError, parseApiErrorDetail } from "./errors";

type QueryValue = string | number | boolean | null | undefined;
type QueryParams = Record<string, QueryValue | QueryValue[]>;

type ApiRequestOptions = {
  method?: string;
  query?: QueryParams;
  body?: BodyInit | Record<string, unknown> | null;
  headers?: HeadersInit;
  signal?: AbortSignal;
  cache?: RequestCache;
};

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const prototype = Object.getPrototypeOf(value);
  return prototype === Object.prototype || prototype === null;
}

function buildUrl(path: string, query?: QueryParams): string {
  const url = path.startsWith("http://") || path.startsWith("https://")
    ? new URL(path)
    : new URL(`${NEXT_PUBLIC_API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`);

  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      const values = Array.isArray(value) ? value : [value];

      values.forEach((item) => {
        if (item !== null && item !== undefined) {
          url.searchParams.append(key, String(item));
        }
      });
    });
  }

  return url.toString();
}

function buildHeaders(headers?: HeadersInit, hasJsonBody = false): Headers {
  const result = new Headers(headers);

  if (!result.has("Accept")) {
    result.set("Accept", "application/json");
  }

  if (hasJsonBody && !result.has("Content-Type")) {
    result.set("Content-Type", "application/json");
  }

  return result;
}

async function readErrorDetail(response: Response): Promise<unknown> {
  const contentType = response.headers.get("Content-Type") || "";

  if (contentType.includes("application/json")) {
    try {
      return await response.json();
    } catch {
      return undefined;
    }
  }

  try {
    const text = await response.text();
    return text || undefined;
  } catch {
    return undefined;
  }
}

async function parseJsonResponse<T>(response: Response): Promise<T> {
  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const hasJsonBody = isPlainObject(options.body);
  const body: BodyInit | null | undefined = hasJsonBody
    ? JSON.stringify(options.body)
    : (options.body as BodyInit | null | undefined);

  const response = await fetch(buildUrl(path, options.query), {
    method: options.method,
    headers: buildHeaders(options.headers, hasJsonBody),
    body,
    signal: options.signal,
    cache: options.cache,
  });

  if (!response.ok) {
    const detail = await readErrorDetail(response);
    throw new ApiError(response.status, detail, parseApiErrorDetail(detail));
  }

  return parseJsonResponse<T>(response);
}

export async function apiRequestVoid(path: string, options: ApiRequestOptions = {}): Promise<void> {
  await apiRequest<void>(path, options);
}
