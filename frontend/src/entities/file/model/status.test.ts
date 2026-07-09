import { describe, expect, it } from "vitest";

import { getFileProcessingVariant, getFileScanLabel, getFileScanVariant } from "./status";

describe("file status mapping", () => {
  it("maps processing statuses to badge variants", () => {
    expect(getFileProcessingVariant("failed")).toBe("danger");
    expect(getFileProcessingVariant("processing")).toBe("warning");
    expect(getFileProcessingVariant("processed")).toBe("success");
    expect(getFileProcessingVariant("pending")).toBe("secondary");
  });

  it("maps scan statuses and attention flag to badge variants", () => {
    expect(getFileScanVariant("clean")).toBe("success");
    expect(getFileScanVariant("suspicious")).toBe("warning");
    expect(getFileScanVariant("infected")).toBe("danger");
    expect(getFileScanVariant("failed")).toBe("danger");
    expect(getFileScanVariant(null)).toBe("secondary");
    expect(getFileScanVariant("clean", true)).toBe("warning");
  });

  it("uses pending as the label for missing scan status", () => {
    expect(getFileScanLabel("clean")).toBe("clean");
    expect(getFileScanLabel(null)).toBe("pending");
  });
});
