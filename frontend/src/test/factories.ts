import type { AlertItem } from "../entities/alert";
import type { StoredFile } from "../entities/file";

export function makeStoredFile(overrides: Partial<StoredFile> = {}): StoredFile {
  return {
    id: "file-1",
    title: "Quarterly report",
    original_name: "quarterly-report.pdf",
    mime_type: "application/pdf",
    size: 2048,
    processing_status: "processed",
    scan_status: "clean",
    scan_details: "No threats found",
    metadata_json: {
      pages: 12,
      archived: false,
    },
    requires_attention: false,
    created_at: "2026-01-01T10:00:00.000Z",
    updated_at: "2026-01-01T11:00:00.000Z",
    ...overrides,
  };
}

export function makeAlert(overrides: Partial<AlertItem> = {}): AlertItem {
  return {
    id: 1,
    file_id: "file-1",
    level: "warning",
    message: "Suspicious content requires review",
    created_at: "2026-01-02T10:00:00.000Z",
    ...overrides,
  };
}
