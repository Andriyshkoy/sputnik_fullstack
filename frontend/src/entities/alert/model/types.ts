export type AlertLevel = "critical" | "warning" | "info" | "success" | (string & {});

export type AlertItem = {
  id: number;
  file_id: string;
  level: AlertLevel;
  message: string;
  created_at: string;
};

export type ListAlertsParams = {
  limit?: number;
  offset?: number;
};
