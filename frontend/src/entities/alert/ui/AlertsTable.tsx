"use client";

import { Button, Spinner, Table } from "react-bootstrap";
import { formatDate } from "../../../shared/lib";
import type { AlertItem } from "../model/types";
import { AlertLevelBadge } from "./AlertLevelBadge";

type AlertsTableProps = {
  alerts: AlertItem[];
  isLoading: boolean;
  onOpenFile?: (fileId: string) => void;
};

export function AlertsTable({ alerts, isLoading, onOpenFile }: AlertsTableProps) {
  if (isLoading) {
    return (
      <div className="d-flex justify-content-center py-5">
        <Spinner animation="border" role="status" aria-label="Загрузка алертов">
          <span className="visually-hidden">Загрузка алертов</span>
        </Spinner>
      </div>
    );
  }

  return (
    <div className="table-responsive">
      <Table hover bordered className="align-middle mb-0">
        <thead className="table-light">
          <tr>
            <th>ID</th>
            <th>File ID</th>
            <th>Уровень</th>
            <th>Сообщение</th>
            <th>Создан</th>
          </tr>
        </thead>
        <tbody>
          {alerts.length === 0 ? (
            <tr>
              <td colSpan={5} className="text-center py-4 text-secondary">
                Алертов пока нет
              </td>
            </tr>
          ) : (
            alerts.map((item) => (
              <tr key={item.id}>
                <td>{item.id}</td>
                <td className="small">
                  {onOpenFile ? (
                    <Button
                      variant="link"
                      size="sm"
                      className="p-0 align-baseline"
                      onClick={() => onOpenFile(item.file_id)}
                    >
                      {item.file_id}
                    </Button>
                  ) : (
                    item.file_id
                  )}
                </td>
                <td>
                  <AlertLevelBadge level={item.level} />
                </td>
                <td>{item.message}</td>
                <td>{formatDate(item.created_at)}</td>
              </tr>
            ))
          )}
        </tbody>
      </Table>
    </div>
  );
}
