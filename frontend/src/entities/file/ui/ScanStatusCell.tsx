"use client";

import { Badge } from "react-bootstrap";
import { getFileScanLabel, getFileScanVariant } from "../model/status";
import type { StoredFile } from "../model/types";

type ScanStatusCellProps = {
  file: StoredFile;
};

export function ScanStatusCell({ file }: ScanStatusCellProps) {
  return (
    <div className="d-flex flex-column gap-1">
      <Badge bg={getFileScanVariant(file.scan_status, file.requires_attention)}>
        {getFileScanLabel(file.scan_status)}
      </Badge>
      <span className="small text-secondary">{file.scan_details ?? "Ожидает обработки"}</span>
    </div>
  );
}
