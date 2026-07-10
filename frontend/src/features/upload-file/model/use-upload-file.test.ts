import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeStoredFile } from "../../../test/factories";
import { useUploadFile } from "./use-upload-file";

const createFileMock = vi.hoisted(() => vi.fn());

vi.mock("../../../entities/file", () => ({
  createFile: createFileMock,
}));

function makeOptions() {
  return {
    onUploaded: vi.fn(),
    onHide: vi.fn(),
  };
}

function makeUploadFile() {
  return new File(["file content"], "contract.txt", { type: "text/plain" });
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((innerResolve, innerReject) => {
    resolve = innerResolve;
    reject = innerReject;
  });

  return { promise, resolve, reject };
}

describe("useUploadFile", () => {
  beforeEach(() => {
    createFileMock.mockReset();
  });

  it("rejects empty form submissions before calling the API", async () => {
    const options = makeOptions();
    const { result } = renderHook(() => useUploadFile(options));
    let isSubmitted = true;

    await act(async () => {
      isSubmitted = await result.current.submit();
    });

    expect(isSubmitted).toBe(false);
    expect(createFileMock).not.toHaveBeenCalled();
    expect(result.current.error).toBe("Укажите название и выберите файл");
  });

  it("rejects titles longer than the backend limit", async () => {
    const options = makeOptions();
    const { result } = renderHook(() => useUploadFile(options));

    act(() => {
      result.current.setTitle("a".repeat(256));
      result.current.setSelectedFile(makeUploadFile());
    });

    let isSubmitted = true;

    await act(async () => {
      isSubmitted = await result.current.submit();
    });

    expect(isSubmitted).toBe(false);
    expect(createFileMock).not.toHaveBeenCalled();
    expect(result.current.error).toBe("Название не должно быть длиннее 255 символов");
  });

  it("trims the title, uploads the selected file, resets state, and notifies callers", async () => {
    const uploadedFile = makeStoredFile({ id: "uploaded" });
    const selectedFile = makeUploadFile();
    const options = makeOptions();
    createFileMock.mockResolvedValue(uploadedFile);
    const { result } = renderHook(() => useUploadFile(options));

    act(() => {
      result.current.setTitle("  Contract draft  ");
      result.current.setSelectedFile(selectedFile);
    });

    let isSubmitted = false;

    await act(async () => {
      isSubmitted = await result.current.submit();
    });

    expect(isSubmitted).toBe(true);
    expect(createFileMock).toHaveBeenCalledWith({
      title: "Contract draft",
      file: selectedFile,
    });
    expect(result.current.title).toBe("");
    expect(result.current.selectedFile).toBeNull();
    expect(result.current.error).toBeNull();
    expect(options.onHide).toHaveBeenCalledTimes(1);
    expect(options.onUploaded).toHaveBeenCalledWith(uploadedFile);
  });

  it("blocks a duplicate submit while an upload is in flight", async () => {
    const uploadedFile = makeStoredFile({ id: "uploaded" });
    const upload = deferred<typeof uploadedFile>();
    const options = makeOptions();
    createFileMock.mockReturnValue(upload.promise);
    const { result } = renderHook(() => useUploadFile(options));

    act(() => {
      result.current.setTitle("Contract");
      result.current.setSelectedFile(makeUploadFile());
    });

    let firstSubmit: Promise<boolean> | undefined;

    act(() => {
      firstSubmit = result.current.submit();
    });

    expect(result.current.isSubmitting).toBe(true);

    let secondResult = true;

    await act(async () => {
      secondResult = await result.current.submit();
    });

    expect(secondResult).toBe(false);
    expect(createFileMock).toHaveBeenCalledTimes(1);

    await act(async () => {
      upload.resolve(uploadedFile);
      await firstSubmit;
    });

    expect(result.current.isSubmitting).toBe(false);
    expect(options.onUploaded).toHaveBeenCalledWith(uploadedFile);
  });

  it("stores API errors locally and keeps the current form values available", async () => {
    const selectedFile = makeUploadFile();
    const options = makeOptions();
    createFileMock.mockRejectedValue(new Error("Backend rejected the file"));
    const { result } = renderHook(() => useUploadFile(options));

    act(() => {
      result.current.setTitle("Contract");
      result.current.setSelectedFile(selectedFile);
    });

    let isSubmitted = true;

    await act(async () => {
      isSubmitted = await result.current.submit();
    });

    expect(isSubmitted).toBe(false);
    expect(result.current.title).toBe("Contract");
    expect(result.current.selectedFile).toBe(selectedFile);
    expect(result.current.isSubmitting).toBe(false);
    expect(result.current.error).toBe("Backend rejected the file");
    expect(options.onHide).not.toHaveBeenCalled();
    expect(options.onUploaded).not.toHaveBeenCalled();
  });

  it("resets the title, selected file, and local error", async () => {
    const selectedFile = makeUploadFile();
    const options = makeOptions();
    const { result } = renderHook(() => useUploadFile(options));

    await act(async () => {
      await result.current.submit();
    });

    act(() => {
      result.current.setTitle("Contract");
      result.current.setSelectedFile(selectedFile);
    });

    expect(result.current.error).toBe("Укажите название и выберите файл");

    act(() => {
      result.current.reset();
    });

    expect(result.current.title).toBe("");
    expect(result.current.selectedFile).toBeNull();
    expect(result.current.error).toBeNull();
  });
});
