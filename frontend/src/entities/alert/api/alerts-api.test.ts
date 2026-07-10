import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "../../../shared/api";
import type { AlertItem } from "../model/types";
import { listAlerts } from "./alerts-api";

vi.mock("../../../shared/api", () => ({
  apiRequest: vi.fn(),
}));

const apiRequestMock = vi.mocked(apiRequest);

const alert: AlertItem = {
  id: 1,
  file_id: "file-1",
  level: "warning",
  message: "Scan requires review",
  created_at: "2026-01-01T00:00:00.000Z",
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("alerts-api", () => {
  it("lists alerts with pagination query params and no-store cache", async () => {
    apiRequestMock.mockResolvedValue([alert]);

    await expect(listAlerts({ limit: 10, offset: 20 })).resolves.toEqual([alert]);

    expect(apiRequestMock).toHaveBeenCalledWith("/alerts", {
      query: { limit: 10, offset: 20 },
      cache: "no-store",
    });
  });

  it("lists alerts with empty params by default", async () => {
    apiRequestMock.mockResolvedValue([]);

    await expect(listAlerts()).resolves.toEqual([]);

    expect(apiRequestMock).toHaveBeenCalledWith("/alerts", {
      query: {},
      cache: "no-store",
    });
  });
});
