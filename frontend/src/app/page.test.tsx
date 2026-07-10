import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import Page from "./page";

const FileDashboardPageMock = vi.hoisted(() => vi.fn(() => null));

vi.mock("../widgets/file-dashboard", () => ({
  FileDashboardPage: FileDashboardPageMock,
}));

describe("Page", () => {
  it("renders the file dashboard entrypoint", () => {
    render(<Page />);

    expect(FileDashboardPageMock).toHaveBeenCalledTimes(1);
  });
});
