import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest, apiRequestVoid, downloadFile } from "../../../shared/api";
import type { StoredFile } from "../model/types";
import {
  createFile,
  deleteFile,
  downloadStoredFile,
  getFile,
  listFiles,
  updateFileTitle,
} from "./files-api";

vi.mock("../../../shared/api", () => ({
  apiRequest: vi.fn(),
  apiRequestVoid: vi.fn(),
  downloadFile: vi.fn(),
}));

const apiRequestMock = vi.mocked(apiRequest);
const apiRequestVoidMock = vi.mocked(apiRequestVoid);
const downloadFileMock = vi.mocked(downloadFile);

const storedFile: StoredFile = {
  id: "file-1",
  title: "Quarterly report",
  original_name: "report.pdf",
  mime_type: "application/pdf",
  size: 1024,
  processing_status: "processed",
  scan_status: "clean",
  scan_details: null,
  metadata_json: { pages: 4 },
  requires_attention: false,
  created_at: "2026-01-01T00:00:00.000Z",
  updated_at: "2026-01-02T00:00:00.000Z",
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("files-api", () => {
  it("lists files with pagination query params and no-store cache", async () => {
    apiRequestMock.mockResolvedValue([storedFile]);

    await expect(listFiles({ limit: 25, offset: 50 })).resolves.toEqual([storedFile]);

    expect(apiRequestMock).toHaveBeenCalledWith("/files", {
      query: { limit: 25, offset: 50 },
      cache: "no-store",
    });
  });

  it("lists files with empty params by default", async () => {
    apiRequestMock.mockResolvedValue([]);

    await expect(listFiles()).resolves.toEqual([]);

    expect(apiRequestMock).toHaveBeenCalledWith("/files", {
      query: {},
      cache: "no-store",
    });
  });

  it("gets a single file with no-store cache", async () => {
    apiRequestMock.mockResolvedValue(storedFile);

    await expect(getFile("file-1")).resolves.toBe(storedFile);

    expect(apiRequestMock).toHaveBeenCalledWith("/files/file-1", {
      cache: "no-store",
    });
  });

  it("creates files as multipart form data", async () => {
    apiRequestMock.mockResolvedValue(storedFile);
    const file = new File(["pdf"], "report.pdf", { type: "application/pdf" });

    await expect(createFile({ title: "Quarterly report", file })).resolves.toBe(storedFile);

    const [, options] = apiRequestMock.mock.calls[0];
    const body = options?.body as FormData;

    expect(apiRequestMock).toHaveBeenCalledWith(
      "/files",
      expect.objectContaining({
        method: "POST",
        body: expect.any(FormData),
      }),
    );
    expect(body.get("title")).toBe("Quarterly report");
    expect(body.get("file")).toBe(file);
  });

  it("updates file titles as JSON payloads", async () => {
    apiRequestMock.mockResolvedValue({ ...storedFile, title: "Updated" });

    await expect(updateFileTitle("file-1", "Updated")).resolves.toMatchObject({ title: "Updated" });

    expect(apiRequestMock).toHaveBeenCalledWith("/files/file-1", {
      method: "PATCH",
      body: { title: "Updated" },
    });
  });

  it("deletes files through the void API helper", async () => {
    apiRequestVoidMock.mockResolvedValue(undefined);

    await expect(deleteFile("file-1")).resolves.toBeUndefined();

    expect(apiRequestVoidMock).toHaveBeenCalledWith("/files/file-1", {
      method: "DELETE",
    });
  });

  it("downloads stored files using their original names", async () => {
    downloadFileMock.mockResolvedValue(undefined);

    await expect(downloadStoredFile(storedFile)).resolves.toBeUndefined();

    expect(downloadFileMock).toHaveBeenCalledWith("/files/file-1/download", {
      filename: "report.pdf",
    });
  });
});
