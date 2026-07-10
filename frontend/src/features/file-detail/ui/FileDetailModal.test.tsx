import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { FileDetailModal } from "./FileDetailModal";

function makeProps() {
  return {
    show: true,
    file: makeStoredFile(),
    isLoading: false,
    errorMessage: null,
    onHide: vi.fn(),
    onRefresh: vi.fn(),
    onDownload: vi.fn(),
    onEdit: vi.fn(),
    onDelete: vi.fn(),
  };
}

describe("FileDetailModal", () => {
  it("renders loading and error states with file actions disabled", () => {
    const props = makeProps();

    render(
      <FileDetailModal
        {...props}
        file={null}
        isLoading
        errorMessage="Не удалось загрузить файл"
      />,
    );

    expect(screen.getByText("Не удалось загрузить файл")).toBeInTheDocument();
    expect(
      screen.getByRole("status", { name: "Загрузка деталей файла" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Обновить" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Изменить" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Скачать" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Удалить" })).toBeDisabled();
  });

  it("renders an empty state when no file is selected", () => {
    const props = makeProps();

    render(<FileDetailModal {...props} file={null} />);

    expect(screen.getByText("Файл не выбран")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Изменить" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Скачать" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Удалить" })).toBeDisabled();
  });

  it("renders file details, metadata, and forwards actions with the current file", () => {
    const file = makeStoredFile({
      id: "detail-file",
      title: "Detailed file",
      original_name: "detailed.pdf",
      size: 3 * 1024 * 1024,
      scan_details: null,
      requires_attention: true,
      metadata_json: {
        pages: 3,
        encrypted: false,
        verified: true,
        nested: { owner: "legal" },
        nullable: null,
        missing: undefined,
      },
    });
    const props = makeProps();

    render(<FileDetailModal {...props} file={file} />);

    expect(screen.getByText("detail-file")).toBeInTheDocument();
    expect(screen.getByText("Detailed file")).toBeInTheDocument();
    expect(screen.getByText("detailed.pdf")).toBeInTheDocument();
    expect(screen.getByText("3.0 MB")).toBeInTheDocument();
    expect(screen.getByText("Нет деталей")).toBeInTheDocument();
    expect(screen.getByText("Метаданные")).toBeInTheDocument();
    expect(screen.getByText("pages")).toBeInTheDocument();
    expect(screen.getByText("encrypted")).toBeInTheDocument();
    expect(screen.getByText("verified")).toBeInTheDocument();
    expect(screen.getByText("verified").closest("tr")).toHaveTextContent("Да");
    expect(screen.getByText("encrypted").closest("tr")).toHaveTextContent("Нет");
    expect(screen.getByText("nullable")).toBeInTheDocument();
    expect(screen.getByText("null")).toBeInTheDocument();
    expect(screen.getByText("missing")).toBeInTheDocument();
    expect(screen.getByText("undefined")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    fireEvent.click(screen.getByRole("button", { name: "Скачать" }));
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    fireEvent.click(screen.getByRole("button", { name: "Закрыть" }));

    expect(props.onRefresh).toHaveBeenCalledTimes(1);
    expect(props.onEdit).toHaveBeenCalledWith(file);
    expect(props.onDownload).toHaveBeenCalledWith(file);
    expect(props.onDelete).toHaveBeenCalledWith(file);
    expect(props.onHide).toHaveBeenCalledTimes(1);
  });

  it("renders scan details and omits refresh when the callback is not provided", () => {
    const props = makeProps();

    render(
      <FileDetailModal
        {...props}
        onRefresh={undefined}
        file={makeStoredFile({ scan_details: "No threats found" })}
      />,
    );

    expect(screen.getAllByText("No threats found")).toHaveLength(2);
    expect(screen.queryByRole("button", { name: "Обновить" })).not.toBeInTheDocument();
  });

  it("keeps file actions disabled while loading an existing file", () => {
    const props = makeProps();

    render(<FileDetailModal {...props} isLoading />);

    expect(screen.getByRole("button", { name: "Обновить" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Изменить" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Скачать" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Удалить" })).toBeDisabled();
  });

  it("renders unavailable and empty metadata messages", () => {
    const props = makeProps();
    const { rerender } = render(
      <FileDetailModal {...props} file={makeStoredFile({ metadata_json: null })} />,
    );

    expect(screen.getByText("Метаданные ещё недоступны")).toBeInTheDocument();

    rerender(<FileDetailModal {...props} file={makeStoredFile({ metadata_json: {} })} />);

    expect(screen.getByText("Метаданные пусты")).toBeInTheDocument();
  });
});
