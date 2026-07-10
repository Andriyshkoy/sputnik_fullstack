import { afterEach, describe, expect, it, vi } from "vitest";

async function loadDownload(apiBaseUrl = "https://api.example.test/v1/") {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", apiBaseUrl);

  return import("./download");
}

function stubFetch(response: Response) {
  const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetchMock);

  return fetchMock;
}

function stubObjectUrls(objectUrl = "blob:test-url") {
  const createObjectURL = vi.fn(() => objectUrl);
  const revokeObjectURL = vi.fn();

  Object.defineProperty(URL, "createObjectURL", {
    configurable: true,
    value: createObjectURL,
  });
  Object.defineProperty(URL, "revokeObjectURL", {
    configurable: true,
    value: revokeObjectURL,
  });

  return { createObjectURL, revokeObjectURL };
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.resetModules();
});

describe("downloadBlob", () => {
  it("builds relative URLs with query params and reads UTF-8 filenames", async () => {
    const { downloadBlob } = await loadDownload();
    const { createObjectURL, revokeObjectURL } = stubObjectUrls();
    const blob = new Blob(["report"], { type: "text/plain" });
    const fetchMock = stubFetch(
      new Response(blob, {
        headers: {
          "Content-Disposition": "attachment; filename*=UTF-8''quarterly%20report.txt",
        },
      }),
    );
    const signal = new AbortController().signal;

    const result = await downloadBlob("files/file-1/download", {
      query: {
        include_metadata: true,
        tag: ["finance", "pdf"],
        empty: null,
        missing: undefined,
      },
      headers: { "X-Download": "1" },
      signal,
      cache: "no-store",
    });

    const [url, init] = fetchMock.mock.calls[0];

    expect(url).toBe(
      "https://api.example.test/v1/files/file-1/download?include_metadata=true&tag=finance&tag=pdf",
    );
    expect((init?.headers as Headers).get("X-Download")).toBe("1");
    expect(init).toMatchObject({ signal, cache: "no-store" });
    expect(createObjectURL).toHaveBeenCalledWith(expect.any(Blob));
    expect(result).toMatchObject({
      blob: expect.any(Blob),
      filename: "quarterly report.txt",
      objectUrl: "blob:test-url",
    });

    result.revoke();

    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test-url");
  });

  it("reads quoted filenames from content disposition headers", async () => {
    const { downloadBlob } = await loadDownload();
    stubObjectUrls();
    stubFetch(
      new Response(new Blob(["plain"]), {
        headers: {
          "Content-Disposition": 'attachment; filename="plain.txt"',
        },
      }),
    );

    const result = await downloadBlob("/files/file-1/download");

    expect(result.filename).toBe("plain.txt");
  });

  it("uses the provided filename and default download name when headers are absent", async () => {
    const { downloadBlob } = await loadDownload();
    stubObjectUrls();
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(new Blob(["fallback"])))
      .mockResolvedValueOnce(new Response(new Blob(["default"])));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      downloadBlob("https://cdn.example.test/file.bin", {
        filename: "fallback.bin",
      }),
    ).resolves.toMatchObject({ filename: "fallback.bin" });
    await expect(downloadBlob("/files/file-2/download")).resolves.toMatchObject({
      filename: "download",
    });

    expect(fetchMock.mock.calls[0][0]).toBe("https://cdn.example.test/file.bin");
  });

  it("rejects failed downloads with the response status", async () => {
    const { downloadBlob } = await loadDownload();
    stubFetch(new Response("missing", { status: 404 }));

    await expect(downloadBlob("/files/missing/download")).rejects.toThrow(
      "Download failed with status 404",
    );
  });
});

describe("downloadFile", () => {
  it("creates, clicks, removes, and revokes a temporary anchor", async () => {
    const { downloadFile } = await loadDownload();
    const { revokeObjectURL } = stubObjectUrls();
    stubFetch(new Response(new Blob(["file"])));
    const anchor = document.createElement("a");
    const clickSpy = vi.spyOn(anchor, "click").mockImplementation(() => undefined);
    vi.spyOn(document, "createElement").mockReturnValue(anchor);

    await downloadFile("/files/file-1/download", { filename: "file.txt" });

    expect(anchor.href).toBe("blob:test-url");
    expect(anchor.download).toBe("file.txt");
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(document.body.contains(anchor)).toBe(false);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test-url");
  });

  it("cleans up the temporary anchor when clicking fails", async () => {
    const { downloadFile } = await loadDownload();
    const { revokeObjectURL } = stubObjectUrls();
    stubFetch(new Response(new Blob(["file"])));
    const anchor = document.createElement("a");
    vi.spyOn(anchor, "click").mockImplementation(() => {
      throw new Error("click blocked");
    });
    vi.spyOn(document, "createElement").mockReturnValue(anchor);

    await expect(downloadFile("/files/file-1/download")).rejects.toThrow("click blocked");

    expect(document.body.contains(anchor)).toBe(false);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test-url");
  });
});
