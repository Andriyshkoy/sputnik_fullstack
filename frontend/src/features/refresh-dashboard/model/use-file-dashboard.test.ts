import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { AlertItem } from "../../../entities/alert";
import type { StoredFile } from "../../../entities/file";
import { makeAlert, makeStoredFile } from "../../../test/factories";
import { addUploadedFileToFirstPage, useFileDashboard } from "./use-file-dashboard";

const fileApiMocks = vi.hoisted(() => ({
  listFiles: vi.fn(),
  getFile: vi.fn(),
  updateFileTitle: vi.fn(),
  deleteFile: vi.fn(),
  downloadStoredFile: vi.fn(),
}));

const alertApiMocks = vi.hoisted(() => ({
  listAlerts: vi.fn(),
}));

vi.mock("../../../entities/file", () => ({
  listFiles: fileApiMocks.listFiles,
  getFile: fileApiMocks.getFile,
  updateFileTitle: fileApiMocks.updateFileTitle,
  deleteFile: fileApiMocks.deleteFile,
  downloadStoredFile: fileApiMocks.downloadStoredFile,
}));

vi.mock("../../../entities/alert", () => ({
  listAlerts: alertApiMocks.listAlerts,
}));

function makeFile(id: string): StoredFile {
  return makeStoredFile({
    id,
    title: `File ${id}`,
    original_name: `${id}.txt`,
  });
}

async function renderLoadedDashboard(files: StoredFile[] = [], alerts: AlertItem[] = []) {
  fileApiMocks.listFiles.mockResolvedValueOnce(files);
  alertApiMocks.listAlerts.mockResolvedValueOnce(alerts);

  const rendered = renderHook(() => useFileDashboard());

  await waitFor(() => expect(rendered.result.current.isLoading).toBe(false));

  return rendered;
}

async function renderDashboardWithSelectedFile(file: StoredFile) {
  const rendered = await renderLoadedDashboard([file]);
  fileApiMocks.getFile.mockResolvedValueOnce(file);

  await act(async () => {
    await rendered.result.current.openFileDetails(file);
  });

  return rendered;
}

function createDeferred<T>() {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });

  return { promise, resolve, reject };
}

async function flushPromises() {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

describe("addUploadedFileToFirstPage", () => {
  it("puts the uploaded file first and keeps the list within the page limit", () => {
    const uploadedFile = makeFile("uploaded");

    expect(
      addUploadedFileToFirstPage([makeFile("a"), makeFile("b"), makeFile("c")], uploadedFile, 3),
    ).toEqual([uploadedFile, makeFile("a"), makeFile("b")]);
  });

  it("removes an existing copy of the uploaded file before slicing", () => {
    const uploadedFile = makeFile("b");

    expect(
      addUploadedFileToFirstPage([makeFile("a"), makeFile("b"), makeFile("c")], uploadedFile, 3),
    ).toEqual([uploadedFile, makeFile("a"), makeFile("c")]);
  });
});

describe("useFileDashboard", () => {
  beforeEach(() => {
    fileApiMocks.listFiles.mockReset();
    fileApiMocks.getFile.mockReset();
    fileApiMocks.updateFileTitle.mockReset();
    fileApiMocks.deleteFile.mockReset();
    fileApiMocks.downloadStoredFile.mockReset();
    alertApiMocks.listAlerts.mockReset();

    fileApiMocks.listFiles.mockResolvedValue([]);
    fileApiMocks.getFile.mockResolvedValue(makeStoredFile());
    fileApiMocks.updateFileTitle.mockResolvedValue(makeStoredFile());
    fileApiMocks.deleteFile.mockResolvedValue(undefined);
    fileApiMocks.downloadStoredFile.mockResolvedValue(undefined);
    alertApiMocks.listAlerts.mockResolvedValue([]);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("loads files and alerts on mount with the default pagination", async () => {
    const files = Array.from({ length: 20 }, (_, index) => makeFile(`file-${index}`));
    const alerts = Array.from({ length: 20 }, (_, index) =>
      makeAlert({ id: index + 1, file_id: `file-${index}` }),
    );

    const { result } = await renderLoadedDashboard(files, alerts);

    expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 20, offset: 0 });
    expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 20, offset: 0 });
    expect(result.current.files).toEqual(files);
    expect(result.current.alerts).toEqual(alerts);
    expect(result.current.filesHasNext).toBe(true);
    expect(result.current.alertsHasNext).toBe(true);
    expect(result.current.errorMessage).toBeNull();
  });

  it("normalizes file pagination changes and reloads the requested page", async () => {
    const { result } = await renderLoadedDashboard();

    fileApiMocks.listFiles.mockClear();

    act(() => {
      result.current.setFilesLimit(2.8);
    });

    await waitFor(() =>
      expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 2, offset: 0 }),
    );
    expect(result.current.filesLimit).toBe(2);
    expect(result.current.filesOffset).toBe(0);

    fileApiMocks.listFiles.mockClear();

    act(() => {
      result.current.setFilesPage(7.7);
    });

    await waitFor(() =>
      expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 2, offset: 7 }),
    );
    expect(result.current.filesOffset).toBe(7);

    fileApiMocks.listFiles.mockClear();

    act(() => {
      result.current.setFilesPage(-10);
    });

    await waitFor(() =>
      expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 2, offset: 0 }),
    );
    expect(result.current.filesOffset).toBe(0);
  });

  it("normalizes alert pagination changes and reloads the requested page", async () => {
    const { result } = await renderLoadedDashboard();

    alertApiMocks.listAlerts.mockClear();

    act(() => {
      result.current.setAlertsLimit(3.9);
    });

    await waitFor(() =>
      expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 3, offset: 0 }),
    );
    expect(result.current.alertsLimit).toBe(3);

    alertApiMocks.listAlerts.mockClear();

    act(() => {
      result.current.setAlertsLimit(Number.POSITIVE_INFINITY);
    });

    await waitFor(() => expect(result.current.alertsLimit).toBe(20));
    await waitFor(() =>
      expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 20, offset: 0 }),
    );

    alertApiMocks.listAlerts.mockClear();

    act(() => {
      result.current.setAlertsPage(13.2);
    });

    await waitFor(() =>
      expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 20, offset: 13 }),
    );
    expect(result.current.alertsOffset).toBe(13);
  });

  it("surfaces load errors and clears every error bucket", async () => {
    fileApiMocks.listFiles.mockRejectedValueOnce(new Error("Files exploded"));
    alertApiMocks.listAlerts.mockRejectedValueOnce(new Error("Alerts exploded"));

    const { result } = renderHook(() => useFileDashboard());

    await waitFor(() => expect(result.current.filesErrorMessage).toBe("Files exploded"));
    await waitFor(() => expect(result.current.alertsErrorMessage).toBe("Alerts exploded"));
    expect(result.current.errorMessage).toBe("Files exploded");

    act(() => {
      result.current.setErrorMessage("Mutation failed");
    });

    expect(result.current.mutationErrorMessage).toBe("Mutation failed");
    expect(result.current.errorMessage).toBe("Mutation failed");

    act(() => {
      result.current.clearError();
    });

    expect(result.current.filesErrorMessage).toBeNull();
    expect(result.current.alertsErrorMessage).toBeNull();
    expect(result.current.mutationErrorMessage).toBeNull();
    expect(result.current.fileDetailErrorMessage).toBeNull();
    expect(result.current.errorMessage).toBeNull();
  });

  it("opens file details, replaces the list item with fresh data, and refreshes selected details", async () => {
    const staleFile = makeStoredFile({ id: "file-1", title: "Stale title" });
    const freshFile = makeStoredFile({ id: "file-1", title: "Fresh title" });
    const refreshedFile = makeStoredFile({ id: "file-1", title: "Refreshed title" });
    const { result } = await renderLoadedDashboard([staleFile]);
    fileApiMocks.getFile.mockResolvedValueOnce(freshFile).mockResolvedValueOnce(refreshedFile);

    await act(async () => {
      await result.current.openFileDetails(staleFile);
    });

    expect(fileApiMocks.getFile).toHaveBeenCalledWith("file-1");
    expect(result.current.selectedFile).toEqual(freshFile);
    expect(result.current.files).toEqual([freshFile]);

    await act(async () => {
      await result.current.refreshSelectedFile();
    });

    expect(result.current.selectedFile).toEqual(refreshedFile);
    expect(result.current.files).toEqual([refreshedFile]);

    act(() => {
      result.current.closeFileDetails();
    });

    expect(result.current.selectedFile).toBeNull();
    expect(result.current.fileDetailErrorMessage).toBeNull();
  });

  it("reports file detail load errors without dropping the optimistic selected file", async () => {
    const staleFile = makeStoredFile({ id: "file-1", title: "Stale title" });
    const { result } = await renderLoadedDashboard([staleFile]);
    fileApiMocks.getFile.mockRejectedValueOnce(new Error("Detail unavailable"));

    await act(async () => {
      await result.current.openFileDetails(staleFile);
    });

    expect(result.current.selectedFile).toEqual(staleFile);
    expect(result.current.fileDetailErrorMessage).toBe("Detail unavailable");
    expect(result.current.isFileDetailLoading).toBe(false);
  });

  it("updates the selected file title and replaces the matching table row", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Old title" });
    const updatedFile = makeStoredFile({ id: "file-1", title: "New title" });
    const { result } = await renderLoadedDashboard([file]);
    fileApiMocks.getFile.mockResolvedValueOnce(file);
    fileApiMocks.updateFileTitle.mockResolvedValueOnce(updatedFile);

    let resultWithoutSelection = true;

    await act(async () => {
      resultWithoutSelection = await result.current.updateSelectedFileTitle("Ignored");
    });

    expect(resultWithoutSelection).toBe(false);
    expect(fileApiMocks.updateFileTitle).not.toHaveBeenCalled();

    await act(async () => {
      await result.current.openFileDetails(file);
    });

    let isUpdated = false;

    await act(async () => {
      isUpdated = await result.current.updateSelectedFileTitle("New title");
    });

    expect(isUpdated).toBe(true);
    expect(fileApiMocks.updateFileTitle).toHaveBeenCalledWith("file-1", "New title");
    expect(result.current.selectedFile).toEqual(updatedFile);
    expect(result.current.files).toEqual([updatedFile]);
    expect(result.current.isUpdatingFileTitle).toBe(false);
  });

  it("keeps the selected file open and reports update title errors", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Old title" });
    const { result } = await renderLoadedDashboard([file]);
    fileApiMocks.getFile.mockResolvedValueOnce(file);
    fileApiMocks.updateFileTitle.mockRejectedValueOnce(new Error("Title rejected"));

    await act(async () => {
      await result.current.openFileDetails(file);
    });

    let isUpdated = true;

    await act(async () => {
      isUpdated = await result.current.updateSelectedFileTitle("Rejected title");
    });

    expect(isUpdated).toBe(false);
    expect(result.current.selectedFile).toEqual(file);
    expect(result.current.mutationErrorMessage).toBe("Title rejected");
    expect(result.current.isUpdatingFileTitle).toBe(false);
  });

  it("deletes the selected file, closes details, and refreshes alerts", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const remainingFile = makeStoredFile({ id: "file-2" });
    const { result } = await renderLoadedDashboard([file, remainingFile]);
    fileApiMocks.getFile.mockResolvedValueOnce(file);
    alertApiMocks.listAlerts.mockClear();

    await act(async () => {
      await result.current.openFileDetails(file);
    });

    let isDeleted = false;

    await act(async () => {
      isDeleted = await result.current.deleteSelectedFile();
    });

    expect(isDeleted).toBe(true);
    expect(fileApiMocks.deleteFile).toHaveBeenCalledWith("file-1");
    expect(result.current.files).toEqual([remainingFile]);
    expect(result.current.selectedFile).toBeNull();
    expect(result.current.isDeletingFile).toBe(false);
    expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 20, offset: 0 });
  });

  it("deletes an unselected list item and reports delete errors", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const failedFile = makeStoredFile({ id: "file-2" });
    const { result } = await renderLoadedDashboard([file, failedFile]);

    await act(async () => {
      await result.current.deleteFileFromList(file);
    });

    expect(fileApiMocks.deleteFile).toHaveBeenCalledWith("file-1");
    expect(result.current.files).toEqual([failedFile]);

    fileApiMocks.deleteFile.mockRejectedValueOnce(new Error("Delete rejected"));

    let isDeleted = true;

    await act(async () => {
      isDeleted = await result.current.deleteFileFromList(failedFile);
    });

    expect(isDeleted).toBe(false);
    expect(result.current.files).toEqual([failedFile]);
    expect(result.current.mutationErrorMessage).toBe("Delete rejected");
    expect(result.current.isDeletingFile).toBe(false);
  });

  it("handles an uploaded file by returning to the first page and refreshing both lists", async () => {
    const existingFile = makeStoredFile({ id: "existing" });
    const uploadedFile = makeStoredFile({ id: "uploaded" });
    const { result } = await renderLoadedDashboard([existingFile]);
    fileApiMocks.listFiles.mockClear();
    alertApiMocks.listAlerts.mockClear();

    act(() => {
      result.current.setFilesPage(20);
    });

    await waitFor(() =>
      expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 20, offset: 20 }),
    );
    await waitFor(() => expect(result.current.files).toEqual([]));

    fileApiMocks.listFiles.mockClear();
    fileApiMocks.listFiles.mockResolvedValue([uploadedFile, existingFile]);
    alertApiMocks.listAlerts.mockResolvedValue([makeAlert({ file_id: "uploaded" })]);

    await act(async () => {
      await result.current.handleFileUploaded(uploadedFile);
    });

    await waitFor(() => expect(result.current.filesOffset).toBe(0));
    await waitFor(() => expect(result.current.files).toEqual([uploadedFile, existingFile]));
    expect(fileApiMocks.listFiles).toHaveBeenCalledWith({ limit: 20, offset: 0 });
    expect(alertApiMocks.listAlerts).toHaveBeenCalledWith({ limit: 20, offset: 0 });
  });

  it("reports download failures and clears stale mutation errors before a successful download", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const { result } = await renderLoadedDashboard([file]);
    fileApiMocks.downloadStoredFile.mockRejectedValueOnce(new Error("Download failed"));

    await act(async () => {
      await result.current.downloadFile(file);
    });

    expect(fileApiMocks.downloadStoredFile).toHaveBeenCalledWith(file);
    expect(result.current.mutationErrorMessage).toBe("Download failed");

    fileApiMocks.downloadStoredFile.mockResolvedValueOnce(undefined);

    await act(async () => {
      await result.current.downloadFile(file);
    });

    expect(result.current.mutationErrorMessage).toBeNull();
  });

  it("normalizes non-finite page offsets and exposes loadData and refresh loading states", async () => {
    const { result } = await renderLoadedDashboard();

    act(() => {
      result.current.setFilesPage(Number.POSITIVE_INFINITY);
      result.current.setAlertsPage(Number.NaN);
    });

    expect(result.current.filesOffset).toBe(0);
    expect(result.current.alertsOffset).toBe(0);

    const loadedFile = makeStoredFile({ id: "loaded" });
    const loadedAlert = makeAlert({ id: 101, file_id: "loaded" });
    const filesLoad = createDeferred<StoredFile[]>();
    const alertsLoad = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockReturnValueOnce(filesLoad.promise);
    alertApiMocks.listAlerts.mockReturnValueOnce(alertsLoad.promise);

    let loadPromise!: Promise<void>;
    act(() => {
      loadPromise = result.current.loadData();
    });

    expect(result.current.isFilesLoading).toBe(true);
    expect(result.current.isAlertsLoading).toBe(true);
    expect(result.current.isRefreshing).toBe(false);

    await act(async () => {
      filesLoad.resolve([loadedFile]);
      alertsLoad.resolve([loadedAlert]);
      await loadPromise;
    });

    expect(result.current.files).toEqual([loadedFile]);
    expect(result.current.alerts).toEqual([loadedAlert]);
    expect(result.current.isLoading).toBe(false);

    const refreshedFile = makeStoredFile({ id: "refreshed" });
    const refreshedAlert = makeAlert({ id: 102, file_id: "refreshed" });
    const filesRefresh = createDeferred<StoredFile[]>();
    const alertsRefresh = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockReturnValueOnce(filesRefresh.promise);
    alertApiMocks.listAlerts.mockReturnValueOnce(alertsRefresh.promise);

    let refreshPromise!: Promise<void>;
    act(() => {
      refreshPromise = result.current.refresh();
    });

    expect(result.current.isFilesLoading).toBe(false);
    expect(result.current.isAlertsLoading).toBe(false);
    expect(result.current.isFilesRefreshing).toBe(true);
    expect(result.current.isAlertsRefreshing).toBe(true);
    expect(result.current.isRefreshing).toBe(true);

    await act(async () => {
      filesRefresh.resolve([refreshedFile]);
      alertsRefresh.resolve([refreshedAlert]);
      await refreshPromise;
    });

    expect(result.current.files).toEqual([refreshedFile]);
    expect(result.current.alerts).toEqual([refreshedAlert]);
    expect(result.current.isRefreshing).toBe(false);
  });

  it("runs silent list reloads without toggling visible loading state", async () => {
    const initialFile = makeStoredFile({ id: "initial" });
    const { result } = await renderLoadedDashboard([initialFile]);
    const silentFile = makeStoredFile({ id: "silent-file" });
    const silentAlert = makeAlert({ id: 201, file_id: "silent-file" });
    fileApiMocks.listFiles.mockResolvedValueOnce([silentFile]);
    alertApiMocks.listAlerts.mockResolvedValueOnce([silentAlert]);

    await act(async () => {
      await Promise.all([
        result.current.loadFiles({ silent: true }),
        result.current.loadAlerts({ silent: true }),
      ]);
    });

    expect(result.current.files).toEqual([silentFile]);
    expect(result.current.alerts).toEqual([silentAlert]);
    expect(result.current.isFilesLoading).toBe(false);
    expect(result.current.isAlertsLoading).toBe(false);
    expect(result.current.isRefreshing).toBe(false);
  });

  it("skips silent list reloads while visible list requests are already in flight", async () => {
    const { result } = await renderLoadedDashboard();
    const filesLoad = createDeferred<StoredFile[]>();
    const alertsLoad = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockReturnValueOnce(filesLoad.promise);
    alertApiMocks.listAlerts.mockReturnValueOnce(alertsLoad.promise);
    fileApiMocks.listFiles.mockClear();
    alertApiMocks.listAlerts.mockClear();

    let loadPromise!: Promise<void>;
    act(() => {
      loadPromise = result.current.loadData();
    });

    expect(fileApiMocks.listFiles).toHaveBeenCalledTimes(1);
    expect(alertApiMocks.listAlerts).toHaveBeenCalledTimes(1);

    await act(async () => {
      await Promise.all([
        result.current.loadFiles({ silent: true }),
        result.current.loadAlerts({ silent: true }),
      ]);
    });

    expect(fileApiMocks.listFiles).toHaveBeenCalledTimes(1);
    expect(alertApiMocks.listAlerts).toHaveBeenCalledTimes(1);

    await act(async () => {
      filesLoad.resolve([]);
      alertsLoad.resolve([]);
      await loadPromise;
    });
  });

  it("ignores stale list successes and keeps the latest request results", async () => {
    const { result } = await renderLoadedDashboard();
    const staleFiles = createDeferred<StoredFile[]>();
    const latestFiles = createDeferred<StoredFile[]>();
    const staleAlerts = createDeferred<AlertItem[]>();
    const latestAlerts = createDeferred<AlertItem[]>();
    const latestFile = makeStoredFile({ id: "latest-file" });
    const latestAlert = makeAlert({ id: 301, file_id: "latest-file" });
    fileApiMocks.listFiles
      .mockReturnValueOnce(staleFiles.promise)
      .mockReturnValueOnce(latestFiles.promise);
    alertApiMocks.listAlerts
      .mockReturnValueOnce(staleAlerts.promise)
      .mockReturnValueOnce(latestAlerts.promise);

    let stalePromise!: Promise<void>;
    let latestPromise!: Promise<void>;
    act(() => {
      stalePromise = result.current.loadData();
    });
    act(() => {
      latestPromise = result.current.loadData();
    });

    await act(async () => {
      staleFiles.resolve([makeStoredFile({ id: "stale-file" })]);
      staleAlerts.resolve([makeAlert({ id: 300, file_id: "stale-file" })]);
      await stalePromise;
    });

    expect(result.current.files).toEqual([]);
    expect(result.current.alerts).toEqual([]);

    await act(async () => {
      latestFiles.resolve([latestFile]);
      latestAlerts.resolve([latestAlert]);
      await latestPromise;
    });

    expect(result.current.files).toEqual([latestFile]);
    expect(result.current.alerts).toEqual([latestAlert]);
  });

  it("ignores stale list failures after newer list requests start", async () => {
    const { result } = await renderLoadedDashboard();
    const staleFiles = createDeferred<StoredFile[]>();
    const latestFiles = createDeferred<StoredFile[]>();
    const staleAlerts = createDeferred<AlertItem[]>();
    const latestAlerts = createDeferred<AlertItem[]>();
    const latestFile = makeStoredFile({ id: "latest-file" });
    const latestAlert = makeAlert({ id: 401, file_id: "latest-file" });
    fileApiMocks.listFiles
      .mockReturnValueOnce(staleFiles.promise)
      .mockReturnValueOnce(latestFiles.promise);
    alertApiMocks.listAlerts
      .mockReturnValueOnce(staleAlerts.promise)
      .mockReturnValueOnce(latestAlerts.promise);

    let stalePromise!: Promise<void>;
    let latestPromise!: Promise<void>;
    act(() => {
      stalePromise = result.current.loadData();
    });
    act(() => {
      latestPromise = result.current.loadData();
    });

    await act(async () => {
      staleFiles.reject(new Error("Stale files failed"));
      staleAlerts.reject(new Error("Stale alerts failed"));
      await stalePromise;
    });

    expect(result.current.filesErrorMessage).toBeNull();
    expect(result.current.alertsErrorMessage).toBeNull();

    await act(async () => {
      latestFiles.resolve([latestFile]);
      latestAlerts.resolve([latestAlert]);
      await latestPromise;
    });

    expect(result.current.files).toEqual([latestFile]);
    expect(result.current.alerts).toEqual([latestAlert]);
    expect(result.current.errorMessage).toBeNull();
  });

  it("ignores list request settlements after unmount", async () => {
    const filesSuccess = createDeferred<StoredFile[]>();
    const alertsSuccess = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockReturnValueOnce(filesSuccess.promise);
    alertApiMocks.listAlerts.mockReturnValueOnce(alertsSuccess.promise);
    const successfulRender = renderHook(() => useFileDashboard());

    successfulRender.unmount();

    await act(async () => {
      filesSuccess.resolve([makeStoredFile({ id: "after-unmount" })]);
      alertsSuccess.resolve([makeAlert({ id: 501 })]);
      await Promise.all([filesSuccess.promise, alertsSuccess.promise]);
    });

    const filesFailure = createDeferred<StoredFile[]>();
    const alertsFailure = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockReturnValueOnce(filesFailure.promise);
    alertApiMocks.listAlerts.mockReturnValueOnce(alertsFailure.promise);
    const failedRender = renderHook(() => useFileDashboard());

    failedRender.unmount();

    await act(async () => {
      filesFailure.reject(new Error("Unmounted files failed"));
      alertsFailure.reject(new Error("Unmounted alerts failed"));
      await Promise.allSettled([filesFailure.promise, alertsFailure.promise]);
    });
  });

  it("refreshes alerts after processing files reach a terminal status", async () => {
    const processingFile = makeStoredFile({ id: "file-1", processing_status: "processing" });
    const processedFile = makeStoredFile({ id: "file-1", processing_status: "processed" });
    const terminalAlert = makeAlert({ id: 601, file_id: "file-1" });
    const { result } = await renderLoadedDashboard([processingFile], []);
    fileApiMocks.listFiles.mockResolvedValueOnce([processedFile]);
    alertApiMocks.listAlerts.mockResolvedValueOnce([terminalAlert]);

    await act(async () => {
      await result.current.loadFiles({ silent: true });
    });

    await waitFor(() => expect(result.current.files).toEqual([processedFile]));
    await waitFor(() => expect(result.current.alerts).toEqual([terminalAlert]));
    expect(result.current.alertsErrorMessage).toBeNull();
  });

  it("reports terminal alert refresh failures and skips them while alerts are in flight", async () => {
    const processingFile = makeStoredFile({ id: "file-1", processing_status: "processing" });
    const processedFile = makeStoredFile({ id: "file-1", processing_status: "processed" });
    const failedRender = await renderLoadedDashboard([processingFile], []);
    fileApiMocks.listFiles.mockResolvedValueOnce([processedFile]);
    alertApiMocks.listAlerts.mockRejectedValueOnce(new Error("Terminal alerts failed"));

    await act(async () => {
      await failedRender.result.current.loadFiles({ silent: true });
    });

    await waitFor(() =>
      expect(failedRender.result.current.alertsErrorMessage).toBe("Terminal alerts failed"),
    );

    const inFlightRender = await renderLoadedDashboard([processingFile], []);
    const pendingAlerts = createDeferred<AlertItem[]>();
    alertApiMocks.listAlerts.mockClear();
    alertApiMocks.listAlerts.mockReturnValueOnce(pendingAlerts.promise);

    let alertsPromise!: Promise<void>;
    act(() => {
      alertsPromise = inFlightRender.result.current.loadAlerts();
    });

    fileApiMocks.listFiles.mockResolvedValueOnce([processedFile]);

    await act(async () => {
      await inFlightRender.result.current.loadFiles({ silent: true });
    });

    expect(alertApiMocks.listAlerts).toHaveBeenCalledTimes(1);

    await act(async () => {
      pendingAlerts.resolve([]);
      await alertsPromise;
    });
  });

  it("ignores stale and unmounted terminal alert refresh settlements", async () => {
    const processingFile = makeStoredFile({ id: "file-1", processing_status: "processing" });
    const processedFile = makeStoredFile({ id: "file-1", processing_status: "processed" });
    const staleRender = await renderLoadedDashboard([processingFile], []);
    const staleTerminalAlerts = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockResolvedValueOnce([processedFile]);
    alertApiMocks.listAlerts.mockReturnValueOnce(staleTerminalAlerts.promise);

    await act(async () => {
      await staleRender.result.current.loadFiles({ silent: true });
    });

    const latestAlerts = createDeferred<AlertItem[]>();
    const latestAlert = makeAlert({ id: 651, file_id: "file-1" });
    alertApiMocks.listAlerts.mockReturnValueOnce(latestAlerts.promise);

    let latestPromise!: Promise<void>;
    act(() => {
      latestPromise = staleRender.result.current.loadAlerts();
    });

    await act(async () => {
      staleTerminalAlerts.resolve([makeAlert({ id: 650, file_id: "file-1" })]);
      await staleTerminalAlerts.promise;
      await Promise.resolve();
    });

    expect(staleRender.result.current.alerts).toEqual([]);

    await act(async () => {
      latestAlerts.resolve([latestAlert]);
      await latestPromise;
    });

    expect(staleRender.result.current.alerts).toEqual([latestAlert]);

    const unmountedRender = await renderLoadedDashboard([processingFile], []);
    const failedTerminalAlerts = createDeferred<AlertItem[]>();
    fileApiMocks.listFiles.mockResolvedValueOnce([processedFile]);
    alertApiMocks.listAlerts.mockReturnValueOnce(failedTerminalAlerts.promise);

    await act(async () => {
      await unmountedRender.result.current.loadFiles({ silent: true });
    });

    unmountedRender.unmount();

    await act(async () => {
      failedTerminalAlerts.reject(new Error("Unmounted terminal refresh failed"));
      await Promise.allSettled([failedTerminalAlerts.promise]);
    });
  });

  it("polls processing files and selected details silently and coalesces in-flight ticks", async () => {
    vi.useFakeTimers();

    const processingFile = makeStoredFile({ id: "file-1", processing_status: "processing" });
    const processedFile = makeStoredFile({ id: "file-1", processing_status: "processed" });
    const terminalAlert = makeAlert({ id: 701, file_id: "file-1" });
    fileApiMocks.listFiles.mockResolvedValueOnce([processingFile]);
    alertApiMocks.listAlerts.mockResolvedValueOnce([]);

    const rendered = renderHook(() => useFileDashboard());

    await flushPromises();
    expect(rendered.result.current.files).toEqual([processingFile]);
    expect(rendered.result.current.isLoading).toBe(false);

    fileApiMocks.getFile.mockResolvedValueOnce(processingFile);

    await act(async () => {
      await rendered.result.current.openFileDetails(processingFile);
    });

    const polledFiles = createDeferred<StoredFile[]>();
    const polledDetails = createDeferred<StoredFile>();
    fileApiMocks.listFiles.mockReturnValueOnce(polledFiles.promise);
    fileApiMocks.getFile.mockReturnValueOnce(polledDetails.promise);
    alertApiMocks.listAlerts.mockResolvedValueOnce([terminalAlert]);
    const listCallsBeforePolling = fileApiMocks.listFiles.mock.calls.length;
    const detailCallsBeforePolling = fileApiMocks.getFile.mock.calls.length;

    await act(async () => {
      vi.advanceTimersByTime(3000);
      await Promise.resolve();
    });

    expect(fileApiMocks.listFiles).toHaveBeenCalledTimes(listCallsBeforePolling + 1);
    expect(fileApiMocks.getFile).toHaveBeenCalledTimes(detailCallsBeforePolling + 1);

    await act(async () => {
      vi.advanceTimersByTime(3000);
      await Promise.resolve();
    });

    expect(fileApiMocks.listFiles).toHaveBeenCalledTimes(listCallsBeforePolling + 1);
    expect(fileApiMocks.getFile).toHaveBeenCalledTimes(detailCallsBeforePolling + 1);

    await act(async () => {
      polledFiles.resolve([processedFile]);
      polledDetails.resolve(processedFile);
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(rendered.result.current.files).toEqual([processedFile]);
    expect(rendered.result.current.selectedFile).toEqual(processedFile);
    expect(rendered.result.current.alerts).toEqual([terminalAlert]);

    rendered.unmount();
  });

  it("opens details by id and ignores stale detail successes and failures", async () => {
    const { result } = await renderLoadedDashboard();
    const staleDetail = createDeferred<StoredFile>();
    const latestDetail = createDeferred<StoredFile>();
    const latestFile = makeStoredFile({ id: "latest-detail", title: "Latest detail" });
    fileApiMocks.getFile
      .mockReturnValueOnce(staleDetail.promise)
      .mockReturnValueOnce(latestDetail.promise);

    let stalePromise!: Promise<void>;
    let latestPromise!: Promise<void>;
    act(() => {
      stalePromise = result.current.openFileDetails("stale-detail");
    });
    act(() => {
      latestPromise = result.current.openFileDetails("latest-detail");
    });

    await act(async () => {
      staleDetail.resolve(makeStoredFile({ id: "stale-detail" }));
      await stalePromise;
    });

    expect(result.current.selectedFile).toBeNull();

    await act(async () => {
      latestDetail.resolve(latestFile);
      await latestPromise;
    });

    expect(result.current.selectedFile).toEqual(latestFile);
    expect(result.current.fileDetailErrorMessage).toBeNull();

    const staleFailure = createDeferred<StoredFile>();
    const freshAfterFailure = createDeferred<StoredFile>();
    const freshFile = makeStoredFile({ id: "fresh-detail", title: "Fresh detail" });
    fileApiMocks.getFile
      .mockReturnValueOnce(staleFailure.promise)
      .mockReturnValueOnce(freshAfterFailure.promise);

    let staleFailurePromise!: Promise<void>;
    let freshPromise!: Promise<void>;
    act(() => {
      staleFailurePromise = result.current.openFileDetails("stale-failure");
    });
    act(() => {
      freshPromise = result.current.openFileDetails("fresh-detail");
    });

    await act(async () => {
      staleFailure.reject(new Error("Ignored detail error"));
      await staleFailurePromise;
    });

    expect(result.current.fileDetailErrorMessage).toBeNull();

    await act(async () => {
      freshAfterFailure.resolve(freshFile);
      await freshPromise;
    });

    expect(result.current.selectedFile).toEqual(freshFile);
    expect(result.current.fileDetailErrorMessage).toBeNull();
  });

  it("ignores file detail settlements after unmount", async () => {
    await renderLoadedDashboard();

    const successDetail = createDeferred<StoredFile>();
    fileApiMocks.getFile.mockReturnValueOnce(successDetail.promise);
    const successfulRender = renderHook(() => useFileDashboard());
    await flushPromises();

    let successPromise!: Promise<void>;
    act(() => {
      successPromise = successfulRender.result.current.openFileDetails("file-1");
    });

    successfulRender.unmount();

    await act(async () => {
      successDetail.resolve(makeStoredFile({ id: "file-1", title: "Unmounted success" }));
      await successPromise;
    });

    const failedDetail = createDeferred<StoredFile>();
    fileApiMocks.getFile.mockReturnValueOnce(failedDetail.promise);
    const failedRender = renderHook(() => useFileDashboard());
    await flushPromises();

    let failurePromise!: Promise<void>;
    act(() => {
      failurePromise = failedRender.result.current.openFileDetails("file-1");
    });

    failedRender.unmount();

    await act(async () => {
      failedDetail.reject(new Error("Unmounted detail failed"));
      await failurePromise;
    });
  });

  it("no-ops selected-file actions when no file is selected", async () => {
    const { result } = await renderLoadedDashboard();
    fileApiMocks.getFile.mockClear();
    fileApiMocks.deleteFile.mockClear();

    await act(async () => {
      await result.current.refreshSelectedFile();
    });

    let isDeleted = true;

    await act(async () => {
      isDeleted = await result.current.deleteSelectedFile();
    });

    expect(isDeleted).toBe(false);
    expect(fileApiMocks.getFile).not.toHaveBeenCalled();
    expect(fileApiMocks.deleteFile).not.toHaveBeenCalled();
  });

  it("closes details when deleting the selected file from the list", async () => {
    const selectedFile = makeStoredFile({ id: "selected-file" });
    const otherFile = makeStoredFile({ id: "other-file" });
    const { result } = await renderLoadedDashboard([selectedFile, otherFile]);
    fileApiMocks.getFile.mockResolvedValueOnce(selectedFile);

    await act(async () => {
      await result.current.openFileDetails(selectedFile);
    });

    await act(async () => {
      await result.current.deleteFileFromList(selectedFile);
    });

    expect(result.current.selectedFile).toBeNull();
    expect(result.current.files).toEqual([otherFile]);
  });

  it("keeps details open and reports selected delete errors", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const { result } = await renderDashboardWithSelectedFile(file);
    fileApiMocks.deleteFile.mockRejectedValueOnce(new Error("Selected delete rejected"));

    let isDeleted = true;

    await act(async () => {
      isDeleted = await result.current.deleteSelectedFile();
    });

    expect(isDeleted).toBe(false);
    expect(result.current.selectedFile).toEqual(file);
    expect(result.current.mutationErrorMessage).toBe("Selected delete rejected");
    expect(result.current.isDeletingFile).toBe(false);
  });

  it("returns mutation results without setting state after update title unmounts", async () => {
    const file = makeStoredFile({ id: "file-1", title: "Before" });
    const updateSuccess = await renderDashboardWithSelectedFile(file);
    const updatedFile = makeStoredFile({ id: "file-1", title: "After" });
    const successfulUpdate = createDeferred<StoredFile>();
    fileApiMocks.updateFileTitle.mockReturnValueOnce(successfulUpdate.promise);

    let successPromise!: Promise<boolean>;
    act(() => {
      successPromise = updateSuccess.result.current.updateSelectedFileTitle("After");
    });

    updateSuccess.unmount();

    await act(async () => {
      successfulUpdate.resolve(updatedFile);
      await expect(successPromise).resolves.toBe(true);
    });

    const updateFailure = await renderDashboardWithSelectedFile(file);
    const failedUpdate = createDeferred<StoredFile>();
    fileApiMocks.updateFileTitle.mockReturnValueOnce(failedUpdate.promise);

    let failurePromise!: Promise<boolean>;
    act(() => {
      failurePromise = updateFailure.result.current.updateSelectedFileTitle("Rejected");
    });

    updateFailure.unmount();

    await act(async () => {
      failedUpdate.reject(new Error("Unmounted update failed"));
      await expect(failurePromise).resolves.toBe(false);
    });
  });

  it("returns deleteSelectedFile results without setting state after unmount", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const deleteSuccess = await renderDashboardWithSelectedFile(file);
    const successfulDelete = createDeferred<void>();
    fileApiMocks.deleteFile.mockReturnValueOnce(successfulDelete.promise);

    let successPromise!: Promise<boolean>;
    act(() => {
      successPromise = deleteSuccess.result.current.deleteSelectedFile();
    });

    deleteSuccess.unmount();

    await act(async () => {
      successfulDelete.resolve();
      await expect(successPromise).resolves.toBe(true);
    });

    const deleteFailure = await renderDashboardWithSelectedFile(file);
    const failedDelete = createDeferred<void>();
    fileApiMocks.deleteFile.mockReturnValueOnce(failedDelete.promise);

    let failurePromise!: Promise<boolean>;
    act(() => {
      failurePromise = deleteFailure.result.current.deleteSelectedFile();
    });

    deleteFailure.unmount();

    await act(async () => {
      failedDelete.reject(new Error("Unmounted delete failed"));
      await expect(failurePromise).resolves.toBe(false);
    });
  });

  it("returns deleteFileFromList results without setting state after unmount", async () => {
    const file = makeStoredFile({ id: "file-1" });
    const deleteSuccess = await renderLoadedDashboard([file]);
    const successfulDelete = createDeferred<void>();
    fileApiMocks.deleteFile.mockReturnValueOnce(successfulDelete.promise);

    let successPromise!: Promise<boolean>;
    act(() => {
      successPromise = deleteSuccess.result.current.deleteFileFromList(file);
    });

    deleteSuccess.unmount();

    await act(async () => {
      successfulDelete.resolve();
      await expect(successPromise).resolves.toBe(true);
    });

    const deleteFailure = await renderLoadedDashboard([file]);
    const failedDelete = createDeferred<void>();
    fileApiMocks.deleteFile.mockReturnValueOnce(failedDelete.promise);

    let failurePromise!: Promise<boolean>;
    act(() => {
      failurePromise = deleteFailure.result.current.deleteFileFromList(file);
    });

    deleteFailure.unmount();

    await act(async () => {
      failedDelete.reject(new Error("Unmounted list delete failed"));
      await expect(failurePromise).resolves.toBe(false);
    });
  });
});
