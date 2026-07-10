import { afterEach, describe, expect, it, vi } from "vitest";

async function loadHttp(apiBaseUrl = "https://api.example.test/v1/") {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", apiBaseUrl);

  return import("./http");
}

function stubFetch(response: Response) {
  const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);

  return fetchMock;
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetModules();
});

describe("apiRequest", () => {
  it("builds relative URLs with query params and serializes plain object bodies as JSON", async () => {
    const { apiRequest } = await loadHttp();
    const fetchMock = stubFetch(Response.json({ id: "file-1" }));
    const signal = new AbortController().signal;

    const result = await apiRequest<{ id: string }>("files", {
      method: "POST",
      query: {
        limit: 10,
        active: true,
        tag: ["reports", "pdf"],
        empty: null,
        missing: undefined,
      },
      body: { title: "Quarterly report" },
      headers: { "X-Trace-Id": "trace-1" },
      signal,
      cache: "no-store",
    });

    expect(result).toEqual({ id: "file-1" });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const [url, init] = fetchMock.mock.calls[0];
    const headers = init?.headers as Headers;

    expect(url).toBe("https://api.example.test/v1/files?limit=10&active=true&tag=reports&tag=pdf");
    expect(init).toMatchObject({
      method: "POST",
      body: JSON.stringify({ title: "Quarterly report" }),
      signal,
      cache: "no-store",
    });
    expect(headers.get("Accept")).toBe("application/json");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(headers.get("X-Trace-Id")).toBe("trace-1");
  });

  it("preserves absolute URLs and does not JSON-encode non-plain bodies", async () => {
    const { apiRequest } = await loadHttp();
    const formData = new FormData();
    formData.append("file", new File(["content"], "report.txt", { type: "text/plain" }));
    const fetchMock = stubFetch(Response.json({ uploaded: true }));

    await apiRequest("https://uploads.example.test/direct", {
      method: "PUT",
      body: formData,
      headers: {
        Accept: "text/plain",
        "Content-Type": "multipart/form-data",
      },
    });

    const [url, init] = fetchMock.mock.calls[0];
    const headers = init?.headers as Headers;

    expect(url).toBe("https://uploads.example.test/direct");
    expect(init?.body).toBe(formData);
    expect(headers.get("Accept")).toBe("text/plain");
    expect(headers.get("Content-Type")).toBe("multipart/form-data");
  });

  it("treats objects with null prototypes as JSON bodies", async () => {
    const { apiRequest } = await loadHttp();
    const body = Object.assign(Object.create(null) as Record<string, unknown>, { title: "Draft" });
    const fetchMock = stubFetch(Response.json({ ok: true }));

    await apiRequest("/files", {
      method: "POST",
      body,
    });

    const [, init] = fetchMock.mock.calls[0];

    expect(init?.body).toBe(JSON.stringify({ title: "Draft" }));
    expect((init?.headers as Headers).get("Content-Type")).toBe("application/json");
  });

  it("does not add JSON content type for null bodies", async () => {
    const { apiRequest } = await loadHttp();
    const fetchMock = stubFetch(Response.json({ ok: true }));

    await apiRequest("/files", {
      method: "POST",
      body: null,
    });

    const [, init] = fetchMock.mock.calls[0];

    expect(init?.body).toBeNull();
    expect((init?.headers as Headers).has("Content-Type")).toBe(false);
  });

  it("returns undefined for 204 responses through apiRequestVoid", async () => {
    const { apiRequestVoid } = await loadHttp();
    const fetchMock = stubFetch(new Response(null, { status: 204 }));

    await expect(apiRequestVoid("/files/file-1", { method: "DELETE" })).resolves.toBeUndefined();

    expect(fetchMock).toHaveBeenCalledWith(
      "https://api.example.test/v1/files/file-1",
      expect.objectContaining({ method: "DELETE" }),
    );
  });

  it("throws ApiError with parsed JSON details for failed responses", async () => {
    const { apiRequest } = await loadHttp();
    stubFetch(Response.json({ detail: "File not found" }, { status: 404 }));

    await expect(apiRequest("/files/missing")).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      detail: { detail: "File not found" },
      message: "File not found",
    });
  });

  it("falls back to status text when JSON error details cannot be parsed", async () => {
    const { apiRequest } = await loadHttp();
    stubFetch(
      new Response("{", {
        status: 500,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(apiRequest("/files/broken")).rejects.toMatchObject({
      name: "ApiError",
      status: 500,
      detail: undefined,
      message: "Request failed with status 500",
    });
  });

  it("uses text response bodies as error details", async () => {
    const { apiRequest } = await loadHttp();
    stubFetch(
      new Response("Forbidden", {
        status: 403,
        headers: { "Content-Type": "text/plain" },
      }),
    );

    await expect(apiRequest("/files/denied")).rejects.toMatchObject({
      name: "ApiError",
      status: 403,
      detail: "Forbidden",
      message: "Forbidden",
    });
  });

  it("falls back to status text for empty error bodies without content type", async () => {
    const { apiRequest } = await loadHttp();
    const response = {
      ok: false,
      status: 418,
      headers: new Headers(),
      text: vi.fn().mockResolvedValue(""),
    } as unknown as Response;

    stubFetch(response);

    await expect(apiRequest("/files/empty-error")).rejects.toMatchObject({
      name: "ApiError",
      status: 418,
      detail: undefined,
      message: "Request failed with status 418",
    });
  });

  it("falls back to status text when text error details cannot be read", async () => {
    const { apiRequest } = await loadHttp();
    const response = {
      ok: false,
      status: 502,
      headers: new Headers({ "Content-Type": "text/plain" }),
      text: vi.fn().mockRejectedValue(new Error("stream failed")),
    } as unknown as Response;

    stubFetch(response);

    await expect(apiRequest("/files/gateway")).rejects.toMatchObject({
      name: "ApiError",
      status: 502,
      detail: undefined,
      message: "Request failed with status 502",
    });
  });
});
