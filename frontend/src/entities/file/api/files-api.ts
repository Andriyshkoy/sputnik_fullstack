import { apiRequest, apiRequestVoid, downloadFile } from "../../../shared/api";
import type { CreateFilePayload, ListFilesParams, StoredFile } from "../model/types";

export function listFiles(params: ListFilesParams = {}): Promise<StoredFile[]> {
  return apiRequest<StoredFile[]>("/files", {
    query: params,
    cache: "no-store",
  });
}

export function getFile(fileId: string): Promise<StoredFile> {
  return apiRequest<StoredFile>(`/files/${fileId}`, {
    cache: "no-store",
  });
}

export function createFile(payload: CreateFilePayload): Promise<StoredFile> {
  const formData = new FormData();
  formData.append("title", payload.title);
  formData.append("file", payload.file);

  return apiRequest<StoredFile>("/files", {
    method: "POST",
    body: formData,
  });
}

export function updateFileTitle(fileId: string, title: string): Promise<StoredFile> {
  return apiRequest<StoredFile>(`/files/${fileId}`, {
    method: "PATCH",
    body: { title },
  });
}

export function deleteFile(fileId: string): Promise<void> {
  return apiRequestVoid(`/files/${fileId}`, {
    method: "DELETE",
  });
}

export function downloadStoredFile(file: StoredFile): Promise<void> {
  return downloadFile(`/files/${file.id}/download`, {
    filename: file.original_name,
  });
}
