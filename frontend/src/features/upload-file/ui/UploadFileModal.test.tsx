import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { UploadFileModal } from "./UploadFileModal";

const createFileMock = vi.hoisted(() => vi.fn());

vi.mock("../../../entities/file", () => ({
  createFile: createFileMock,
}));

function makeProps() {
  return {
    show: true,
    onHide: vi.fn(),
    onUploaded: vi.fn(),
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });

  return { promise, resolve };
}

describe("UploadFileModal", () => {
  beforeEach(() => {
    createFileMock.mockReset();
  });

  it("submits the entered title and selected file through the upload workflow", async () => {
    const uploadedFile = makeStoredFile({ id: "uploaded" });
    const upload = deferred<typeof uploadedFile>();
    const selectedFile = new File(["payload"], "payload.txt", { type: "text/plain" });
    const props = makeProps();
    createFileMock.mockReturnValue(upload.promise);

    render(<UploadFileModal {...props} />);

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "  Evidence file  " },
    });
    const fileInput = screen.getByLabelText("Файл") as HTMLInputElement;
    Object.defineProperty(fileInput, "files", {
      value: [selectedFile],
      configurable: true,
    });
    fireEvent.change(fileInput);
    const form = screen.getByRole("button", { name: "Сохранить" }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form as HTMLFormElement);

    await waitFor(() =>
      expect(createFileMock).toHaveBeenCalledWith({
        title: "Evidence file",
        file: selectedFile,
      }),
    );
    expect(screen.getByRole("button", { name: /Загрузка/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Отмена" })).toBeDisabled();

    upload.resolve(uploadedFile);

    await waitFor(() => expect(props.onUploaded).toHaveBeenCalledWith(uploadedFile));
    expect(props.onHide).toHaveBeenCalledTimes(1);
  });

  it("disables every control while the parent dashboard is refreshing", () => {
    const props = makeProps();

    render(<UploadFileModal {...props} disabled />);

    expect(screen.getByLabelText("Название")).toBeDisabled();
    expect(screen.getByLabelText("Файл")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Отмена" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Сохранить" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Close" })).not.toBeInTheDocument();
  });

  it("renders form validation errors inside the modal", () => {
    const props = makeProps();

    render(<UploadFileModal {...props} />);

    const form = screen.getByRole("button", { name: "Сохранить" }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form as HTMLFormElement);

    expect(createFileMock).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Укажите название и выберите файл");
  });

  it("clears the selected file when the file input has no files collection", () => {
    const props = makeProps();

    render(<UploadFileModal {...props} />);

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "Evidence file" },
    });
    const fileInput = screen.getByLabelText("Файл") as HTMLInputElement;
    Object.defineProperty(fileInput, "files", {
      value: null,
      configurable: true,
    });
    fireEvent.change(fileInput);

    const form = screen.getByRole("button", { name: "Сохранить" }).closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form as HTMLFormElement);

    expect(createFileMock).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Укажите название и выберите файл");
  });

  it("keeps the modal open with current values after an upload failure and allows retry", async () => {
    const uploadedFile = makeStoredFile({ id: "uploaded-after-retry" });
    const selectedFile = new File(["payload"], "payload.txt", { type: "text/plain" });
    const props = makeProps();
    createFileMock
      .mockRejectedValueOnce(new Error("Backend rejected the file"))
      .mockResolvedValueOnce(uploadedFile);

    render(<UploadFileModal {...props} />);

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "Evidence file" },
    });
    const fileInput = screen.getByLabelText("Файл") as HTMLInputElement;
    Object.defineProperty(fileInput, "files", {
      value: [selectedFile],
      configurable: true,
    });
    fireEvent.change(fileInput);

    const submitButton = screen.getByRole("button", { name: "Сохранить" });
    const form = submitButton.closest("form");
    expect(form).not.toBeNull();
    fireEvent.submit(form as HTMLFormElement);

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("Backend rejected the file"),
    );
    expect(screen.getByLabelText("Название")).toHaveValue("Evidence file");
    expect((screen.getByLabelText("Файл") as HTMLInputElement).files?.[0]).toBe(selectedFile);
    expect(props.onHide).not.toHaveBeenCalled();
    expect(props.onUploaded).not.toHaveBeenCalled();

    fireEvent.submit(form as HTMLFormElement);

    await waitFor(() => expect(props.onUploaded).toHaveBeenCalledWith(uploadedFile));
    expect(createFileMock).toHaveBeenCalledTimes(2);
    expect(props.onHide).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["cancel button", () => fireEvent.click(screen.getByRole("button", { name: "Отмена" }))],
    ["header close", () => fireEvent.click(screen.getByRole("button", { name: "Close" }))],
    ["backdrop", () => fireEvent.click(screen.getByRole("dialog"))],
  ])("resets entered values and clears the file input when closed from the %s", (_, closeModal) => {
    const props = makeProps();
    const selectedFile = new File(["payload"], "payload.txt", { type: "text/plain" });

    render(<UploadFileModal {...props} />);

    fireEvent.submit(screen.getByRole("button", { name: "Сохранить" }).closest("form") as HTMLFormElement);
    expect(screen.getByRole("alert")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "Evidence file" },
    });
    const fileInput = screen.getByLabelText("Файл") as HTMLInputElement;
    Object.defineProperty(fileInput, "files", {
      value: [selectedFile],
      configurable: true,
    });
    fireEvent.change(fileInput);

    closeModal();

    expect(props.onHide).toHaveBeenCalledTimes(1);
    expect(screen.getByLabelText("Название")).toHaveValue("");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Файл")).not.toBe(fileInput);
  });
});
