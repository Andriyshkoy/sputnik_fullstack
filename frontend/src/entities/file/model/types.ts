export type FileProcessingStatus =
  | "pending"
  | "processing"
  | "processed"
  | "failed"
  | (string & {});

export type FileScanStatus =
  | "pending"
  | "clean"
  | "suspicious"
  | "infected"
  | "failed"
  | (string & {});

export type StoredFile = {
  id: string;
  title: string;
  original_name: string;
  mime_type: string;
  size: number;
  processing_status: FileProcessingStatus;
  scan_status: FileScanStatus | null;
  scan_details: string | null;
  metadata_json: Record<string, unknown> | null;
  requires_attention: boolean;
  created_at: string;
  updated_at: string;
};

export type ListFilesParams = {
  limit?: number;
  offset?: number;
};

export type CreateFilePayload = {
  title: string;
  file: File;
};
