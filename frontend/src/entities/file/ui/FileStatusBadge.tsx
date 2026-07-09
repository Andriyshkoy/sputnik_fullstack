"use client";

import { Badge } from "react-bootstrap";
import { getFileProcessingVariant } from "../model/status";
import type { FileProcessingStatus } from "../model/types";

type FileStatusBadgeProps = {
  status: FileProcessingStatus;
};

export function FileStatusBadge({ status }: FileStatusBadgeProps) {
  return <Badge bg={getFileProcessingVariant(status)}>{status}</Badge>;
}
