import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ComponentProps } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeAlert, makeStoredFile } from "../../../test/factories";
import { FileDashboardPage } from "./FileDashboardPage";

const useFileDashboardMock = vi.hoisted(() => vi.fn());
const uploadFileModalPropsMock = vi.hoisted(() => vi.fn());

vi.mock("../../../features/refresh-dashboard", () => ({
  useFileDashboard: useFileDashboardMock,
}));

vi.mock("../../../features/upload-file", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../../features/upload-file")>();
  const ActualUploadFileModal = actual.UploadFileModal;

  return {
    ...actual,
    UploadFileModal: (props: ComponentProps<typeof ActualUploadFileModal>) => {
      uploadFileModalPropsMock(props);
      return <ActualUploadFileModal {...props} />;
    },
  };
});

function makeDashboardState(overrides = {}) {
  return {
    files: [makeStoredFile({ id: "file-1", title: "Page file" })],
    alerts: [makeAlert({ id: 10, file_id: "file-1", message: "Needs review" })],
    isFilesLoading: false,
    isAlertsLoading: false,
    isRefreshing: false,
    filesErrorMessage: null,
    alertsErrorMessage: null,
    mutationErrorMessage: null,
    filesLimit: 20,
    filesOffset: 0,
    filesHasNext: true,
    alertsLimit: 20,
    alertsOffset: 0,
    alertsHasNext: true,
    selectedFile: null,
    isFileDetailLoading: false,
    isUpdatingFileTitle: false,
    isDeletingFile: false,
    fileDetailErrorMessage: null,
    refresh: vi.fn().mockResolvedValue(undefined),
    handleFileUploaded: vi.fn().mockResolvedValue(undefined),
    downloadFile: vi.fn().mockResolvedValue(undefined),
    setErrorMessage: vi.fn(),
    setFilesPage: vi.fn(),
    setFilesLimit: vi.fn(),
    setAlertsPage: vi.fn(),
    setAlertsLimit: vi.fn(),
    openFileDetails: vi.fn().mockResolvedValue(undefined),
    closeFileDetails: vi.fn(),
    refreshSelectedFile: vi.fn().mockResolvedValue(undefined),
    updateSelectedFileTitle: vi.fn().mockResolvedValue(true),
    deleteSelectedFile: vi.fn().mockResolvedValue(true),
    deleteFileFromList: vi.fn().mockResolvedValue(true),
    ...overrides,
  };
}

describe("FileDashboardPage", () => {
  beforeEach(() => {
    useFileDashboardMock.mockReset();
    uploadFileModalPropsMock.mockReset();
  });

  it("renders dashboard data, errors, refresh action, and pagination callbacks", () => {
    const state = makeDashboardState({
      filesErrorMessage: "Files failed",
      alertsErrorMessage: "Alerts failed",
      mutationErrorMessage: "Mutation failed",
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    expect(screen.getByRole("heading", { name: "Управление файлами" })).toBeInTheDocument();
    expect(screen.getByText("Page file")).toBeInTheDocument();
    expect(screen.getByText("Needs review")).toBeInTheDocument();
    expect(screen.getByText("Files failed")).toBeInTheDocument();
    expect(screen.getByText("Alerts failed")).toBeInTheDocument();
    expect(screen.getByText("Mutation failed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Следующая страница" })[0]);
    fireEvent.change(screen.getAllByRole("combobox", { name: "Строк на странице" })[0], {
      target: { value: "10" },
    });
    fireEvent.click(screen.getAllByRole("button", { name: "Следующая страница" })[1]);

    expect(state.refresh).toHaveBeenCalledTimes(1);
    expect(state.setFilesPage).toHaveBeenCalledWith(20);
    expect(state.setFilesLimit).toHaveBeenCalledWith(10);
    expect(state.setAlertsPage).toHaveBeenCalledWith(20);
  });

  it("dismisses mutation errors through the dashboard alert", () => {
    const state = makeDashboardState({
      mutationErrorMessage: "Mutation failed",
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Close alert" }));

    expect(state.setErrorMessage).toHaveBeenCalledWith(null);
  });

  it("does not pass dashboard error handling to the upload modal", () => {
    const state = makeDashboardState();
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    const [uploadModalProps] = uploadFileModalPropsMock.mock.calls.at(-1) ?? [];
    expect(uploadModalProps).toBeDefined();
    expect(uploadModalProps).not.toHaveProperty("onError");
  });

  it("opens the upload modal and disables it while the dashboard is refreshing", () => {
    const state = makeDashboardState({ isRefreshing: true });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Добавить файл" }));

    expect(screen.getAllByText("Добавить файл").length).toBeGreaterThan(1);
    expect(screen.getByLabelText("Название")).toBeDisabled();
    expect(screen.getByLabelText("Файл")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Сохранить" })).toBeDisabled();
  });

  it("opens the upload modal from the empty table action", async () => {
    const state = makeDashboardState({ files: [] });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getAllByRole("button", { name: "Добавить файл" })[1]);

    expect(screen.getByLabelText("Название")).toBeInTheDocument();
    expect(screen.getByLabelText("Файл")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));

    await waitFor(() => expect(screen.queryByLabelText("Название")).not.toBeInTheDocument());
  });

  it("opens details from files and alerts", () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      selectedFile: file,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));

    expect(state.openFileDetails).toHaveBeenCalledWith(file);
    expect(screen.getByText("Детали файла")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "file-1" }));

    expect(state.openFileDetails).toHaveBeenCalledWith("file-1");
  });

  it("closes and refreshes the selected file details modal", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      selectedFile: file,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Детали файла")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Обновить" }));
    fireEvent.click(within(dialog).getByRole("button", { name: "Закрыть" }));

    expect(state.refreshSelectedFile).toHaveBeenCalledTimes(1);
    expect(state.closeFileDetails).toHaveBeenCalledTimes(1);
  });

  it("shows the detail modal while a file detail request is loading", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      selectedFile: null,
      isFileDetailLoading: true,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Детали файла")).toBeInTheDocument();
    expect(document.body.querySelector(".spinner-border")).toBeInTheDocument();
  });

  it("shows the detail modal when a file detail request fails before selection", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      selectedFile: null,
      fileDetailErrorMessage: "Detail failed",
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Detail failed")).toBeInTheDocument();
  });

  it("opens the edit modal from a table row and submits the new title", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({ files: [file] });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));

    expect(state.openFileDetails).toHaveBeenCalledWith(file);
    await screen.findByText("Изменить название");

    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "  Renamed page file  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() =>
      expect(state.updateSelectedFileTitle).toHaveBeenCalledWith("Renamed page file"),
    );
  });

  it("opens edit immediately for the selected file and uses the selected details", () => {
    const listFile = makeStoredFile({ id: "file-1", title: "List title" });
    const selectedFile = makeStoredFile({ id: "file-1", title: "Selected title" });
    const state = makeDashboardState({
      files: [listFile],
      selectedFile,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));

    expect(state.openFileDetails).not.toHaveBeenCalled();
    expect(screen.getByText("Изменить название")).toBeInTheDocument();
    expect(screen.getByLabelText("Название")).toHaveValue("Selected title");
  });

  it("hides the edit modal when the user cancels editing", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({ files: [file] });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    await screen.findByText("Изменить название");
    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));

    await waitFor(() => expect(screen.queryByText("Изменить название")).not.toBeInTheDocument());
  });

  it("keeps the edit modal open when title update is unsuccessful", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      updateSelectedFileTitle: vi.fn().mockResolvedValue(false),
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    await screen.findByText("Изменить название");
    fireEvent.change(screen.getByLabelText("Название"), {
      target: { value: "Still pending" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => expect(state.updateSelectedFileTitle).toHaveBeenCalledWith("Still pending"));
    expect(screen.getByText("Изменить название")).toBeInTheDocument();
  });

  it("deletes a list item through the delete modal", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({ files: [file] });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Удалить" }));

    await waitFor(() => expect(state.deleteFileFromList).toHaveBeenCalledWith(file));
    expect(state.deleteSelectedFile).not.toHaveBeenCalled();
  });

  it("keeps the delete modal open when deletion fails", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    let resolveDelete: (isDeleted: boolean) => void = () => undefined;
    const deleteFileFromList = vi.fn(
      () =>
        new Promise<boolean>((resolve) => {
          resolveDelete = resolve;
        }),
    );
    const state = makeDashboardState({
      files: [file],
      deleteFileFromList,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Удалить" }));

    await waitFor(() => expect(state.deleteFileFromList).toHaveBeenCalledWith(file));

    await act(async () => {
      resolveDelete(false);
    });

    expect(screen.getByText("Удалить файл")).toBeInTheDocument();
  });

  it("hides the delete modal when the user cancels deletion", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({ files: [file] });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));
    expect(screen.getByText("Удалить файл")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Отмена" }));

    await waitFor(() => expect(screen.queryByText("Удалить файл")).not.toBeInTheDocument());
  });

  it("uses selected-file deletion when the detail modal targets the selected file", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Page file" });
    const state = makeDashboardState({
      files: [file],
      selectedFile: file,
    });
    useFileDashboardMock.mockReturnValue(state);

    render(<FileDashboardPage />);

    fireEvent.click(screen.getByRole("button", { name: "Детали" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Удалить" })[1]);
    const dialog = (await screen.findByText("Удалить файл")).closest(
      '[role="dialog"]',
    ) as HTMLElement;
    fireEvent.click(within(dialog).getByRole("button", { name: "Удалить" }));

    await waitFor(() => expect(state.deleteSelectedFile).toHaveBeenCalledTimes(1));
    expect(state.deleteFileFromList).not.toHaveBeenCalled();
  });
});
