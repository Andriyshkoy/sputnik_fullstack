import { describe, expect, it } from "vitest";

import { ApiError, getApiErrorMessage, parseApiErrorDetail } from "./errors";

describe("parseApiErrorDetail", () => {
  it("returns string details directly", () => {
    expect(parseApiErrorDetail("File is too large")).toBe("File is too large");
    expect(parseApiErrorDetail({ detail: "Unauthorized" })).toBe("Unauthorized");
  });

  it("formats FastAPI validation array details", () => {
    expect(
      parseApiErrorDetail([
        { loc: ["body", "title"], msg: "Field required", type: "missing" },
        { loc: ["body", "files", 0], msg: "Invalid file", type: "value_error" },
      ]),
    ).toBe("body.title: Field required; body.files.0: Invalid file");
  });

  it("uses validation type and generic validation fallback when message is absent", () => {
    expect(parseApiErrorDetail([{ loc: ["query", "limit"], type: "int_parsing" }, {}])).toBe(
      "query.limit: int_parsing; Validation error",
    );
  });
});

describe("getApiErrorMessage", () => {
  it("returns ApiError messages", () => {
    expect(getApiErrorMessage(new ApiError(400, "Bad request"))).toBe("Bad request");
  });

  it("uses the fallback for unparseable errors", () => {
    expect(getApiErrorMessage({ detail: { reason: "unknown shape" } }, "Upload failed")).toBe(
      "Upload failed",
    );
  });
});
