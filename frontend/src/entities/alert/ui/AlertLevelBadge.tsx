"use client";

import { Badge } from "react-bootstrap";
import { getAlertLevelVariant } from "../model/status";
import type { AlertLevel } from "../model/types";

type AlertLevelBadgeProps = {
  level: AlertLevel;
};

export function AlertLevelBadge({ level }: AlertLevelBadgeProps) {
  return <Badge bg={getAlertLevelVariant(level)}>{level}</Badge>;
}
