import { describe, expect, it } from "vitest";

import { getAlertLevelVariant } from "./status";

describe("alert status mapping", () => {
  it("maps alert levels to badge variants", () => {
    expect(getAlertLevelVariant("critical")).toBe("danger");
    expect(getAlertLevelVariant("warning")).toBe("warning");
    expect(getAlertLevelVariant("success")).toBe("success");
    expect(getAlertLevelVariant("info")).toBe("info");
    expect(getAlertLevelVariant("custom")).toBe("secondary");
  });
});
