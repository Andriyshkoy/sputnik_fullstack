import type { FileProcessingStatus, FileScanStatus } from "./types";

export function getFileProcessingVariant(status: FileProcessingStatus): string {
  if (status === "failed") {
    return "danger";
  }

  if (status === "processing") {
    return "warning";
  }

  if (status === "processed") {
    return "success";
  }

  return "secondary";
}

export function getFileScanVariant(
  status: FileScanStatus | null,
  requiresAttention = false,
): string {
  if (requiresAttention) {
    return "warning";
  }

  if (status === "infected" || status === "failed") {
    return "danger";
  }

  if (status === "suspicious") {
    return "warning";
  }

  if (status === "clean") {
    return "success";
  }

  return "secondary";
}

export function getFileScanLabel(status: FileScanStatus | null): string {
  return status ?? "pending";
}
