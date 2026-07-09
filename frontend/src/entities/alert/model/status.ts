import type { AlertLevel } from "./types";

export function getAlertLevelVariant(level: AlertLevel): string {
  if (level === "critical") {
    return "danger";
  }

  if (level === "warning") {
    return "warning";
  }

  if (level === "success") {
    return "success";
  }

  if (level === "info") {
    return "info";
  }

  return "secondary";
}
