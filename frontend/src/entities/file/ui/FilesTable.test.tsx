import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { FilesTable } from "./FilesTable";

describe("FilesTable", () => {
  it("renders a loading spinner while files are loading", () => {
    render(<FilesTable files={[]} isLoading onDownload={vi.fn()} />);

    expect(screen.getByRole("status", { name: "Загрузка файлов" })).toBeInTheDocument();
  });

  it("renders an empty state with the provided action", () => {
    render(
      <FilesTable
        files={[]}
        isLoading={false}
        onDownload={vi.fn()}
        emptyAction={<button type="button">Upload first file</button>}
      />,
    );

    expect(screen.getByText("Файлы пока не загружены")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload first file" })).toBeInTheDocument();
  });

  it("renders file data and calls row action callbacks with the selected file", () => {
    const file = makeStoredFile({
      id: "file-actions",
      title: "Actionable file",
      original_name: "actionable.txt",
      mime_type: "text/plain",
      size: 1536,
      processing_status: "processing",
      scan_status: "suspicious",
      scan_details: "Macro-like content",
      requires_attention: true,
    });
    const onOpenDetails = vi.fn();
    const onEdit = vi.fn();
    const onDownload = vi.fn();
    const onDelete = vi.fn();

    render(
      <FilesTable
        files={[file]}
        isLoading={false}
        onOpenDetails={onOpenDetails}
        onEdit={onEdit}
        onDownload={onDownload}
        onDelete={onDelete}
      />,
    );

    expect(screen.getByText("Actionable file")).toBeInTheDocument();
    expect(screen.getByText("file-actions")).toBeInTheDocument();
    expect(screen.getByText("actionable.txt")).toBeInTheDocument();
    expect(screen.getByText("text/plain")).toBeInTheDocument();
    expect(screen.getByText("1.5 KB")).toBeInTheDocument();
    expect(screen.getByText("processing")).toBeInTheDocument();
    expect(screen.getByText("suspicious")).toBeInTheDocument();
    expect(screen.getByText("Macro-like content")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));
    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    fireEvent.click(screen.getByRole("button", { name: "Скачать" }));
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));

    expect(onOpenDetails).toHaveBeenCalledWith(file);
    expect(onEdit).toHaveBeenCalledWith(file);
    expect(onDownload).toHaveBeenCalledWith(file);
    expect(onDelete).toHaveBeenCalledWith(file);
  });

  it("omits optional action buttons when callbacks are not provided", () => {
    render(<FilesTable files={[makeStoredFile()]} isLoading={false} onDownload={vi.fn()} />);

    expect(screen.queryByRole("button", { name: "Детали" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Изменить" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Скачать" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Удалить" })).not.toBeInTheDocument();
  });
});
