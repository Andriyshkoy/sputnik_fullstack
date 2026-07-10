import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeAlert } from "../../../test/factories";
import { AlertsTable } from "./AlertsTable";

describe("AlertsTable", () => {
  it("renders a loading spinner while alerts are loading", () => {
    render(<AlertsTable alerts={[]} isLoading />);

    expect(screen.getByRole("status", { name: "Загрузка алертов" })).toBeInTheDocument();
  });

  it("renders an empty state when there are no alerts", () => {
    render(<AlertsTable alerts={[]} isLoading={false} />);

    expect(screen.getByText("Алертов пока нет")).toBeInTheDocument();
  });

  it("renders alerts and opens the related file when file id is clicked", () => {
    const alert = makeAlert({
      id: 42,
      file_id: "file-42",
      level: "critical",
      message: "Virus signature detected",
    });
    const onOpenFile = vi.fn();

    render(<AlertsTable alerts={[alert]} isLoading={false} onOpenFile={onOpenFile} />);

    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("critical")).toBeInTheDocument();
    expect(screen.getByText("Virus signature detected")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "file-42" }));

    expect(onOpenFile).toHaveBeenCalledWith("file-42");
  });

  it("renders a plain file id when open callback is not provided", () => {
    render(<AlertsTable alerts={[makeAlert({ file_id: "file-plain" })]} isLoading={false} />);

    expect(screen.getByText("file-plain")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "file-plain" })).not.toBeInTheDocument();
  });
});
