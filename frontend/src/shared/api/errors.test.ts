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

  it("ignores validation arrays with invalid item shapes", () => {
    expect(parseApiErrorDetail(["not a validation object"])).toBeUndefined();
    expect(parseApiErrorDetail([{ loc: "body", msg: "Invalid location shape" }])).toBeUndefined();
    expect(parseApiErrorDetail([{ loc: ["body"], msg: 400 }])).toBeUndefined();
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

  it("uses the fallback for empty ApiError and Error messages", () => {
    const apiError = new ApiError(500, "Server failed");
    apiError.message = "";

    expect(getApiErrorMessage(apiError, "Fallback API failure")).toBe("Fallback API failure");
    expect(getApiErrorMessage(new Error(""), "Fallback generic failure")).toBe(
      "Fallback generic failure",
    );
  });
});
