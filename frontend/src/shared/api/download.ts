import { NEXT_PUBLIC_API_BASE_URL } from "../config/env";

type QueryValue = string | number | boolean | null | undefined;
type QueryParams = Record<string, QueryValue | QueryValue[]>;

type DownloadOptions = {
  query?: QueryParams;
  filename?: string;
  headers?: HeadersInit;
  signal?: AbortSignal;
  cache?: RequestCache;
};

type DownloadResult = {
  blob: Blob;
  filename: string;
  objectUrl: string;
  revoke: () => void;
};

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

function buildHeaders(headers?: HeadersInit): Headers {
  return new Headers(headers);
}

function getFilenameFromDisposition(disposition: string | null): string | undefined {
  if (!disposition) {
    return undefined;
  }

  const utfFilename = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  if (utfFilename?.[1]) {
    return decodeURIComponent(utfFilename[1].trim().replace(/^"|"$/g, ""));
  }

  const filename = disposition.match(/filename=([^;]+)/i);
  return filename?.[1]?.trim().replace(/^"|"$/g, "");
}

export async function downloadBlob(path: string, options: DownloadOptions = {}): Promise<DownloadResult> {
  const response = await fetch(buildUrl(path, options.query), {
    headers: buildHeaders(options.headers),
    signal: options.signal,
    cache: options.cache,
  });

  if (!response.ok) {
    throw new Error(`Download failed with status ${response.status}`);
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);

  return {
    blob,
    filename: getFilenameFromDisposition(response.headers.get("Content-Disposition")) || options.filename || "download",
    objectUrl,
    revoke: () => URL.revokeObjectURL(objectUrl),
  };
}

export async function downloadFile(path: string, options: DownloadOptions = {}): Promise<void> {
  const download = await downloadBlob(path, options);
  const anchor = document.createElement("a");

  try {
    anchor.href = download.objectUrl;
    anchor.download = download.filename;
    document.body.appendChild(anchor);
    anchor.click();
  } finally {
    anchor.remove();
    download.revoke();
  }
}
