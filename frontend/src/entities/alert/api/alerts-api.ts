import { apiRequest } from "../../../shared/api";
import type { AlertItem, ListAlertsParams } from "../model/types";

export function listAlerts(params: ListAlertsParams = {}): Promise<AlertItem[]> {
  return apiRequest<AlertItem[]>("/alerts", {
    query: params,
    cache: "no-store",
  });
}
