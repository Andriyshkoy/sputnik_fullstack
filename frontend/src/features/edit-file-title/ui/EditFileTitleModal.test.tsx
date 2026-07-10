import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { EditFileTitleModal } from "./EditFileTitleModal";

function makeProps() {
  return {
    show: true,
    file: makeStoredFile({ title: "Original title" }),
    isSubmitting: false,
    onHide: vi.fn(),
    onSubmit: vi.fn(),
    errorMessage: null,
  };
}

describe("EditFileTitleModal", () => {
  it("prefills the title from the selected file and resets it when the file changes", () => {
    const props = makeProps();
    const { rerender } = render(<EditFileTitleModal {...props} />);
    const input = screen.getByLabelText("Название") as HTMLInputElement;

    expect(input.value).toBe("Original title");

    rerender(
      <EditFileTitleModal
        {...props}
        file={makeStoredFile({ id: "file-2", title: "Second title" })}
      />,
    );

    expect(input.value).toBe("Second title");
  });

  it("waits until the modal is shown before prefilling the title", () => {
    const props = makeProps();
    const { rerender } = render(<EditFileTitleModal {...props} show={false} />);

    expect(screen.queryByLabelText("Название")).not.toBeInTheDocument();

    rerender(<EditFileTitleModal {...props} show />);

    expect(screen.getByLabelText("Название")).toHaveValue("Original title");
  });

  it("submits a trimmed changed title", () => {
    const props = makeProps();

    render(<EditFileTitleModal {...props} />);

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "  Updated title  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    expect(props.onSubmit).toHaveBeenCalledWith("Updated title");
  });

  it("keeps submit disabled for unchanged, empty, and too-long titles", () => {
    const props = makeProps();

    render(<EditFileTitleModal {...props} />);

    const input = screen.getByLabelText("Название");
    const saveButton = screen.getByRole("button", { name: "Сохранить" });
    const form = saveButton.closest("form");
    expect(form).not.toBeNull();

    expect(saveButton).toBeDisabled();
    fireEvent.submit(form as HTMLFormElement);
    expect(props.onSubmit).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "   " } });
    expect(saveButton).toBeDisabled();
    fireEvent.submit(form as HTMLFormElement);
    expect(props.onSubmit).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "a".repeat(256) } });
    expect(saveButton).toBeDisabled();
    fireEvent.submit(form as HTMLFormElement);
    expect(props.onSubmit).not.toHaveBeenCalled();
  });

  it("disables controls and hides the close button while submitting", () => {
    const props = makeProps();

    render(<EditFileTitleModal {...props} isSubmitting />);

    expect(screen.getByText("Сохранение...")).toBeInTheDocument();
    expect(screen.getByLabelText("Название")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Отмена" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Сохранение/ })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
  });

  it("shows mutation errors and disables input when file is missing", () => {
    const props = makeProps();

    render(
      <EditFileTitleModal
        {...props}
        file={null}
        errorMessage="Не удалось обновить название файла"
      />,
    );

    expect(screen.getByText("Не удалось обновить название файла")).toBeInTheDocument();
    expect(screen.getByLabelText("Название")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Сохранить" })).toBeDisabled();
  });
});
