import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { DeleteFileModal } from "./DeleteFileModal";

function makeProps() {
  return {
    show: true,
    file: makeStoredFile({ title: "File to remove" }),
    isDeleting: false,
    onHide: vi.fn(),
    onConfirm: vi.fn(),
    errorMessage: null,
  };
}

describe("DeleteFileModal", () => {
  it("renders the selected file name and confirms deletion with that file", () => {
    const file = makeStoredFile({ id: "delete-me", title: "Delete me" });
    const props = makeProps();

    render(<DeleteFileModal {...props} file={file} />);

    expect(screen.getByText("Delete me")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));

    expect(props.onConfirm).toHaveBeenCalledWith(file);
  });

  it("closes through the cancel button and displays mutation errors", () => {
    const props = makeProps();

    render(<DeleteFileModal {...props} errorMessage="Не удалось удалить файл" />);

    expect(screen.getByText("Не удалось удалить файл")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));

    expect(props.onHide).toHaveBeenCalledTimes(1);
  });

  it("falls back to the original name and then a generic file name", () => {
    const props = makeProps();
    const { rerender } = render(
      <DeleteFileModal
        {...props}
        file={makeStoredFile({ title: "", original_name: "fallback.txt" })}
      />,
    );

    expect(screen.getByText("fallback.txt")).toBeInTheDocument();

    rerender(<DeleteFileModal {...props} file={null} />);

    expect(screen.getByText("выбранный файл")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Удалить" })).toBeDisabled();
  });

  it("disables controls and hides the close button while deleting", () => {
    const props = makeProps();

    render(<DeleteFileModal {...props} isDeleting />);

    expect(screen.getByText("Удаление...")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Отмена" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Удаление/ })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
  });
});
