import { afterEach, describe, expect, it, vi } from "vitest";

async function loadEnv(apiBaseUrl: string) {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_API_BASE_URL", apiBaseUrl);

  return import("./env");
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("NEXT_PUBLIC_API_BASE_URL", () => {
  it("uses the default API base URL when the env value is empty", async () => {
    const { NEXT_PUBLIC_API_BASE_URL } = await loadEnv("");

    expect(NEXT_PUBLIC_API_BASE_URL).toBe("http://127.0.0.1:8000");
  });

  it("removes trailing slashes from a configured API base URL", async () => {
    const { NEXT_PUBLIC_API_BASE_URL } = await loadEnv("https://api.example.test/v1///");

    expect(NEXT_PUBLIC_API_BASE_URL).toBe("https://api.example.test/v1");
  });
});
