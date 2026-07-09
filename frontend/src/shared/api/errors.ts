type FastApiValidationLocation = Array<string | number>;

type FastApiValidationError = {
  loc?: FastApiValidationLocation;
  msg?: string;
  type?: string;
};

type BackendErrorPayload = {
  detail?: string | FastApiValidationError[] | unknown;
};

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, detail: unknown, message?: string) {
    super(message || parseApiErrorDetail(detail) || `Request failed with status ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isFastApiValidationError(value: unknown): value is FastApiValidationError {
  if (!isRecord(value)) {
    return false;
  }

  return (
    (value.loc === undefined || Array.isArray(value.loc)) &&
    (value.msg === undefined || typeof value.msg === "string") &&
    (value.type === undefined || typeof value.type === "string")
  );
}

function formatValidationLocation(loc: FastApiValidationLocation | undefined): string {
  if (!loc || loc.length === 0) {
    return "";
  }

  return `${loc.map(String).join(".")}: `;
}

export function parseApiErrorDetail(detail: unknown): string | undefined {
  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail) && detail.every(isFastApiValidationError)) {
    return detail
      .map((item) => `${formatValidationLocation(item.loc)}${item.msg || item.type || "Validation error"}`)
      .join("; ");
  }

  if (isRecord(detail) && "detail" in detail) {
    return parseApiErrorDetail((detail as BackendErrorPayload).detail);
  }

  return undefined;
}

export function getApiErrorMessage(error: unknown, fallback = "Request failed"): string {
  if (error instanceof ApiError) {
    return error.message || fallback;
  }

  if (error instanceof Error) {
    return error.message || fallback;
  }

  const parsed = parseApiErrorDetail(error);
  return parsed || fallback;
}
