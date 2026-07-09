"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { listAlerts } from "../../../entities/alert";
import type { AlertItem } from "../../../entities/alert";
import {
  deleteFile,
  downloadStoredFile,
  getFile,
  listFiles,
  updateFileTitle,
} from "../../../entities/file";
import type { StoredFile } from "../../../entities/file";
import { getApiErrorMessage } from "../../../shared/api";

const DEFAULT_PAGE_LIMIT = 20;
const POLLING_INTERVAL_MS = 3000;

type LoadDataOptions = {
  refresh?: boolean;
};

type ListLoadOptions = LoadDataOptions & {
  silent?: boolean;
};

type FilePageParams = {
  limit: number;
  offset: number;
};

type UseFileDashboardResult = {
  files: StoredFile[];
  alerts: AlertItem[];
  isFilesLoading: boolean;
  isAlertsLoading: boolean;
  isFilesRefreshing: boolean;
  isAlertsRefreshing: boolean;
  filesErrorMessage: string | null;
  alertsErrorMessage: string | null;
  mutationErrorMessage: string | null;
  filesLimit: number;
  filesOffset: number;
  filesHasNext: boolean;
  alertsLimit: number;
  alertsOffset: number;
  alertsHasNext: boolean;
  selectedFile: StoredFile | null;
  isFileDetailLoading: boolean;
  isUpdatingFileTitle: boolean;
  isDeletingFile: boolean;
  fileDetailErrorMessage: string | null;
  loadFiles: (options?: ListLoadOptions) => Promise<void>;
  loadAlerts: (options?: ListLoadOptions) => Promise<void>;
  setFilesPage: (nextOffset: number) => void;
  setFilesLimit: (nextLimit: number) => void;
  setAlertsPage: (nextOffset: number) => void;
  setAlertsLimit: (nextLimit: number) => void;
  openFileDetails: (fileOrId: StoredFile | string) => Promise<void>;
  closeFileDetails: () => void;
  refreshSelectedFile: () => Promise<void>;
  updateSelectedFileTitle: (title: string) => Promise<boolean>;
  deleteSelectedFile: () => Promise<boolean>;
  deleteFileFromList: (file: StoredFile) => Promise<boolean>;
  isLoading: boolean;
  isRefreshing: boolean;
  errorMessage: string | null;
  loadData: (options?: LoadDataOptions) => Promise<void>;
  refresh: () => Promise<void>;
  handleFileUploaded: (file: StoredFile) => Promise<void>;
  downloadFile: (file: StoredFile) => Promise<void>;
  clearError: () => void;
  setErrorMessage: (message: string | null) => void;
};

function isProcessingInProgress(file: StoredFile): boolean {
  return file.processing_status === "uploaded" || file.processing_status === "processing";
}

function normalizePageValue(value: number, fallback: number): number {
  if (!Number.isFinite(value)) {
    return fallback;
  }

  return Math.max(0, Math.trunc(value));
}

function normalizeLimitValue(value: number): number {
  if (!Number.isFinite(value)) {
    return DEFAULT_PAGE_LIMIT;
  }

  return Math.max(1, Math.trunc(value));
}

export function addUploadedFileToFirstPage(
  currentFiles: StoredFile[],
  uploadedFile: StoredFile,
  limit: number,
): StoredFile[] {
  return [
    uploadedFile,
    ...currentFiles.filter((file) => file.id !== uploadedFile.id),
  ].slice(0, limit);
}

export function useFileDashboard(): UseFileDashboardResult {
  const [files, setFiles] = useState<StoredFile[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [isFilesLoading, setIsFilesLoading] = useState(true);
  const [isAlertsLoading, setIsAlertsLoading] = useState(true);
  const [isFilesRefreshing, setIsFilesRefreshing] = useState(false);
  const [isAlertsRefreshing, setIsAlertsRefreshing] = useState(false);
  const [filesErrorMessage, setFilesErrorMessage] = useState<string | null>(null);
  const [alertsErrorMessage, setAlertsErrorMessage] = useState<string | null>(null);
  const [mutationErrorMessage, setMutationErrorMessage] = useState<string | null>(null);
  const [filesLimit, setFilesLimitState] = useState(DEFAULT_PAGE_LIMIT);
  const [filesOffset, setFilesOffset] = useState(0);
  const [alertsLimit, setAlertsLimitState] = useState(DEFAULT_PAGE_LIMIT);
  const [alertsOffset, setAlertsOffset] = useState(0);
  const [selectedFile, setSelectedFile] = useState<StoredFile | null>(null);
  const [isFileDetailLoading, setIsFileDetailLoading] = useState(false);
  const [isUpdatingFileTitle, setIsUpdatingFileTitle] = useState(false);
  const [isDeletingFile, setIsDeletingFile] = useState(false);
  const [fileDetailErrorMessage, setFileDetailErrorMessage] = useState<string | null>(null);

  const mountedRef = useRef(false);
  const filesRequestIdRef = useRef(0);
  const alertsRequestIdRef = useRef(0);
  const fileDetailRequestIdRef = useRef(0);
  const filesRequestInFlightRef = useRef(false);
  const alertsRequestInFlightRef = useRef(false);
  const fileDetailRequestInFlightRef = useRef(false);
  const filesRef = useRef<StoredFile[]>([]);
  const selectedFileRef = useRef<StoredFile | null>(null);

  const refreshAlertsAfterTerminalStatus = useCallback(() => {
    if (!alertsRequestInFlightRef.current) {
      void (async () => {
        const requestId = alertsRequestIdRef.current + 1;
        alertsRequestIdRef.current = requestId;
        alertsRequestInFlightRef.current = true;

        try {
          const alertsData = await listAlerts({ limit: alertsLimit, offset: alertsOffset });

          if (!mountedRef.current || requestId !== alertsRequestIdRef.current) {
            return;
          }

          setAlerts(alertsData);
          setAlertsErrorMessage(null);
        } catch (error) {
          if (!mountedRef.current || requestId !== alertsRequestIdRef.current) {
            return;
          }

          setAlertsErrorMessage(getApiErrorMessage(error, "Не удалось загрузить алерты"));
        } finally {
          if (requestId === alertsRequestIdRef.current) {
            alertsRequestInFlightRef.current = false;
          }
        }
      })();
    }
  }, [alertsLimit, alertsOffset]);

  const replaceFileInList = useCallback((updatedFile: StoredFile) => {
    setFiles((currentFiles) =>
      currentFiles.map((file) => (file.id === updatedFile.id ? updatedFile : file)),
    );
  }, []);

  const clearError = useCallback(() => {
    setFilesErrorMessage(null);
    setAlertsErrorMessage(null);
    setMutationErrorMessage(null);
    setFileDetailErrorMessage(null);
  }, []);

  const setErrorMessage = useCallback((message: string | null) => {
    setMutationErrorMessage(message);
  }, []);

  const loadAlerts = useCallback(
    async (options: ListLoadOptions = {}) => {
      if (options.silent && alertsRequestInFlightRef.current) {
        return;
      }

      const requestId = alertsRequestIdRef.current + 1;
      alertsRequestIdRef.current = requestId;
      alertsRequestInFlightRef.current = true;

      if (!options.silent) {
        if (options.refresh) {
          setIsAlertsRefreshing(true);
          setIsAlertsLoading(false);
        } else {
          setIsAlertsLoading(true);
          setIsAlertsRefreshing(false);
        }
      }

      setAlertsErrorMessage(null);

      try {
        const alertsData = await listAlerts({ limit: alertsLimit, offset: alertsOffset });

        if (!mountedRef.current || requestId !== alertsRequestIdRef.current) {
          return;
        }

        setAlerts(alertsData);
      } catch (error) {
        if (!mountedRef.current || requestId !== alertsRequestIdRef.current) {
          return;
        }

        setAlertsErrorMessage(getApiErrorMessage(error, "Не удалось загрузить алерты"));
      } finally {
        if (requestId === alertsRequestIdRef.current) {
          alertsRequestInFlightRef.current = false;
        }

        if (!mountedRef.current || requestId !== alertsRequestIdRef.current || options.silent) {
          return;
        }

        if (options.refresh) {
          setIsAlertsRefreshing(false);
        } else {
          setIsAlertsLoading(false);
        }
      }
    },
    [alertsLimit, alertsOffset],
  );

  const loadFilesPage = useCallback(
    async (params: FilePageParams, options: ListLoadOptions = {}) => {
      if (options.silent && filesRequestInFlightRef.current) {
        return;
      }

      const requestId = filesRequestIdRef.current + 1;
      filesRequestIdRef.current = requestId;
      filesRequestInFlightRef.current = true;
      const hadProcessingFiles = filesRef.current.some(isProcessingInProgress);

      if (!options.silent) {
        if (options.refresh) {
          setIsFilesRefreshing(true);
          setIsFilesLoading(false);
        } else {
          setIsFilesLoading(true);
          setIsFilesRefreshing(false);
        }
      }

      setFilesErrorMessage(null);

      try {
        const filesData = await listFiles(params);

        if (!mountedRef.current || requestId !== filesRequestIdRef.current) {
          return;
        }

        setFiles(filesData);

        if (hadProcessingFiles && !filesData.some(isProcessingInProgress)) {
          refreshAlertsAfterTerminalStatus();
        }
      } catch (error) {
        if (!mountedRef.current || requestId !== filesRequestIdRef.current) {
          return;
        }

        setFilesErrorMessage(getApiErrorMessage(error, "Не удалось загрузить файлы"));
      } finally {
        if (requestId === filesRequestIdRef.current) {
          filesRequestInFlightRef.current = false;
        }

        if (!mountedRef.current || requestId !== filesRequestIdRef.current || options.silent) {
          return;
        }

        if (options.refresh) {
          setIsFilesRefreshing(false);
        } else {
          setIsFilesLoading(false);
        }
      }
    },
    [refreshAlertsAfterTerminalStatus],
  );

  const loadFiles = useCallback(
    async (options: ListLoadOptions = {}) => {
      await loadFilesPage({ limit: filesLimit, offset: filesOffset }, options);
    },
    [filesLimit, filesOffset, loadFilesPage],
  );

  const loadData = useCallback(
    async (options: LoadDataOptions = {}) => {
      await Promise.all([loadFiles(options), loadAlerts(options)]);
    },
    [loadAlerts, loadFiles],
  );

  const refresh = useCallback(() => loadData({ refresh: true }), [loadData]);

  const setFilesPage = useCallback((nextOffset: number) => {
    setFilesOffset(normalizePageValue(nextOffset, 0));
  }, []);

  const setFilesLimit = useCallback((nextLimit: number) => {
    setFilesLimitState(normalizeLimitValue(nextLimit));
    setFilesOffset(0);
  }, []);

  const setAlertsPage = useCallback((nextOffset: number) => {
    setAlertsOffset(normalizePageValue(nextOffset, 0));
  }, []);

  const setAlertsLimit = useCallback((nextLimit: number) => {
    setAlertsLimitState(normalizeLimitValue(nextLimit));
    setAlertsOffset(0);
  }, []);

  const fetchFileDetails = useCallback(
    async (fileId: string, options: ListLoadOptions = {}) => {
      if (options.silent && fileDetailRequestInFlightRef.current) {
        return;
      }

      const requestId = fileDetailRequestIdRef.current + 1;
      fileDetailRequestIdRef.current = requestId;
      fileDetailRequestInFlightRef.current = true;
      const previousFile = selectedFileRef.current?.id === fileId ? selectedFileRef.current : null;
      const hadProcessingFile = previousFile ? isProcessingInProgress(previousFile) : false;

      if (!options.silent) {
        setIsFileDetailLoading(true);
      }

      setFileDetailErrorMessage(null);

      try {
        const fileData = await getFile(fileId);

        if (!mountedRef.current || requestId !== fileDetailRequestIdRef.current) {
          return;
        }

        setSelectedFile(fileData);
        replaceFileInList(fileData);

        if (hadProcessingFile && !isProcessingInProgress(fileData)) {
          refreshAlertsAfterTerminalStatus();
        }
      } catch (error) {
        if (!mountedRef.current || requestId !== fileDetailRequestIdRef.current) {
          return;
        }

        setFileDetailErrorMessage(getApiErrorMessage(error, "Не удалось загрузить файл"));
      } finally {
        if (requestId === fileDetailRequestIdRef.current) {
          fileDetailRequestInFlightRef.current = false;
        }

        if (!mountedRef.current || requestId !== fileDetailRequestIdRef.current || options.silent) {
          return;
        }

        setIsFileDetailLoading(false);
      }
    },
    [refreshAlertsAfterTerminalStatus, replaceFileInList],
  );

  const openFileDetails = useCallback(
    async (fileOrId: StoredFile | string) => {
      const fileId = typeof fileOrId === "string" ? fileOrId : fileOrId.id;

      if (typeof fileOrId !== "string") {
        setSelectedFile(fileOrId);
      }

      await fetchFileDetails(fileId);
    },
    [fetchFileDetails],
  );

  const closeFileDetails = useCallback(() => {
    fileDetailRequestIdRef.current += 1;
    fileDetailRequestInFlightRef.current = false;
    setSelectedFile(null);
    setIsFileDetailLoading(false);
    setFileDetailErrorMessage(null);
  }, []);

  const refreshSelectedFile = useCallback(async () => {
    const currentFile = selectedFileRef.current;

    if (!currentFile) {
      return;
    }

    await fetchFileDetails(currentFile.id, { refresh: true });
  }, [fetchFileDetails]);

  const handleFileUploaded = useCallback(
    async (file: StoredFile) => {
      setMutationErrorMessage(null);
      setFilesErrorMessage(null);
      setFilesOffset(0);
      setFiles((currentFiles) => addUploadedFileToFirstPage(currentFiles, file, filesLimit));

      await Promise.all([
        loadFilesPage({ limit: filesLimit, offset: 0 }, { refresh: true }),
        loadAlerts({ refresh: true }),
      ]);
    },
    [filesLimit, loadAlerts, loadFilesPage],
  );

  const updateSelectedFileTitle = useCallback(
    async (title: string) => {
      const currentFile = selectedFileRef.current;

      if (!currentFile) {
        return false;
      }

      setMutationErrorMessage(null);
      setIsUpdatingFileTitle(true);

      try {
        const updatedFile = await updateFileTitle(currentFile.id, title);

        if (!mountedRef.current) {
          return true;
        }

        setSelectedFile(updatedFile);
        replaceFileInList(updatedFile);
        return true;
      } catch (error) {
        if (!mountedRef.current) {
          return false;
        }

        setMutationErrorMessage(getApiErrorMessage(error, "Не удалось обновить название файла"));
        return false;
      } finally {
        if (mountedRef.current) {
          setIsUpdatingFileTitle(false);
        }
      }
    },
    [replaceFileInList],
  );

  const deleteSelectedFile = useCallback(async () => {
    const currentFile = selectedFileRef.current;

    if (!currentFile) {
      return false;
    }

    setMutationErrorMessage(null);
    setIsDeletingFile(true);

    try {
      await deleteFile(currentFile.id);

      if (!mountedRef.current) {
        return true;
      }

      setFiles((currentFiles) => currentFiles.filter((file) => file.id !== currentFile.id));
      closeFileDetails();
      await loadAlerts({ refresh: true });
      return true;
    } catch (error) {
      if (!mountedRef.current) {
        return false;
      }

      setMutationErrorMessage(getApiErrorMessage(error, "Не удалось удалить файл"));
      return false;
    } finally {
      if (mountedRef.current) {
        setIsDeletingFile(false);
      }
    }
  }, [closeFileDetails, loadAlerts]);

  const deleteFileFromList = useCallback(
    async (fileToDelete: StoredFile) => {
      setMutationErrorMessage(null);
      setIsDeletingFile(true);

      try {
        await deleteFile(fileToDelete.id);

        if (!mountedRef.current) {
          return true;
        }

        setFiles((currentFiles) => currentFiles.filter((file) => file.id !== fileToDelete.id));

        if (selectedFileRef.current?.id === fileToDelete.id) {
          closeFileDetails();
        }

        await loadAlerts({ refresh: true });
        return true;
      } catch (error) {
        if (!mountedRef.current) {
          return false;
        }

        setMutationErrorMessage(getApiErrorMessage(error, "Не удалось удалить файл"));
        return false;
      } finally {
        if (mountedRef.current) {
          setIsDeletingFile(false);
        }
      }
    },
    [closeFileDetails, loadAlerts],
  );

  const downloadFile = useCallback(async (file: StoredFile) => {
    try {
      setMutationErrorMessage(null);
      await downloadStoredFile(file);
    } catch (error) {
      setMutationErrorMessage(getApiErrorMessage(error, "Не удалось скачать файл"));
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;

    return () => {
      mountedRef.current = false;
      filesRequestIdRef.current += 1;
      alertsRequestIdRef.current += 1;
      fileDetailRequestIdRef.current += 1;
    };
  }, []);

  useEffect(() => {
    filesRef.current = files;
  }, [files]);

  useEffect(() => {
    selectedFileRef.current = selectedFile;
  }, [selectedFile]);

  useEffect(() => {
    void loadFiles();
  }, [loadFiles]);

  useEffect(() => {
    void loadAlerts();
  }, [loadAlerts]);

  useEffect(() => {
    if (!files.some(isProcessingInProgress)) {
      return;
    }

    const intervalId = window.setInterval(() => {
      void loadFiles({ silent: true });
    }, POLLING_INTERVAL_MS);

    return () => {
      window.clearInterval(intervalId);
    };
  }, [files, loadFiles]);

  useEffect(() => {
    if (!selectedFile || !isProcessingInProgress(selectedFile)) {
      return;
    }

    const intervalId = window.setInterval(() => {
      void fetchFileDetails(selectedFile.id, { silent: true });
    }, POLLING_INTERVAL_MS);

    return () => {
      window.clearInterval(intervalId);
    };
  }, [fetchFileDetails, selectedFile]);

  const isLoading = isFilesLoading || isAlertsLoading;
  const isRefreshing = isFilesRefreshing || isAlertsRefreshing;
  const errorMessage =
    mutationErrorMessage ?? filesErrorMessage ?? alertsErrorMessage ?? fileDetailErrorMessage;
  const filesHasNext = files.length === filesLimit;
  const alertsHasNext = alerts.length === alertsLimit;

  return {
    files,
    alerts,
    isFilesLoading,
    isAlertsLoading,
    isFilesRefreshing,
    isAlertsRefreshing,
    filesErrorMessage,
    alertsErrorMessage,
    mutationErrorMessage,
    filesLimit,
    filesOffset,
    filesHasNext,
    alertsLimit,
    alertsOffset,
    alertsHasNext,
    selectedFile,
    isFileDetailLoading,
    isUpdatingFileTitle,
    isDeletingFile,
    fileDetailErrorMessage,
    loadFiles,
    loadAlerts,
    setFilesPage,
    setFilesLimit,
    setAlertsPage,
    setAlertsLimit,
    openFileDetails,
    closeFileDetails,
    refreshSelectedFile,
    updateSelectedFileTitle,
    deleteSelectedFile,
    deleteFileFromList,
    isLoading,
    isRefreshing,
    errorMessage,
    loadData,
    refresh,
    handleFileUploaded,
    downloadFile,
    clearError,
    setErrorMessage,
  };
}
