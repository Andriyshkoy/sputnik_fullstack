"use client";

import type { ReactNode } from "react";
import { Button, ButtonGroup, Spinner, Table } from "react-bootstrap";
import { formatDate, formatSize } from "../../../shared/lib";
import type { StoredFile } from "../model/types";
import { DownloadFileButton } from "./DownloadFileButton";
import { FileStatusBadge } from "./FileStatusBadge";
import { ScanStatusCell } from "./ScanStatusCell";

type FilesTableProps = {
  files: StoredFile[];
  isLoading: boolean;
  onDownload: (file: StoredFile) => void | Promise<void>;
  onOpenDetails?: (file: StoredFile) => void;
  onEdit?: (file: StoredFile) => void;
  onDelete?: (file: StoredFile) => void;
  emptyAction?: ReactNode;
};

export function FilesTable({
  files,
  isLoading,
  onDownload,
  onOpenDetails,
  onEdit,
  onDelete,
  emptyAction,
}: FilesTableProps) {
  if (isLoading) {
    return (
      <div className="d-flex justify-content-center py-5">
        <Spinner animation="border" role="status" aria-label="Загрузка файлов">
          <span className="visually-hidden">Загрузка файлов</span>
        </Spinner>
      </div>
    );
  }

  return (
    <div className="table-responsive">
      <Table hover bordered className="align-middle mb-0">
        <thead className="table-light">
          <tr>
            <th>Название</th>
            <th>Файл</th>
            <th>MIME</th>
            <th>Размер</th>
            <th>Статус</th>
            <th>Проверка</th>
            <th>Создан</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {files.length === 0 ? (
            <tr>
              <td colSpan={8} className="text-center py-4 text-secondary">
                <div className="d-flex flex-column align-items-center gap-2">
                  <span>Файлы пока не загружены</span>
                  {emptyAction}
                </div>
              </td>
            </tr>
          ) : (
            files.map((file) => (
              <tr key={file.id}>
                <td>
                  <div className="fw-semibold">{file.title}</div>
                  <div className="small text-secondary">{file.id}</div>
                </td>
                <td>{file.original_name}</td>
                <td>{file.mime_type}</td>
                <td>{formatSize(file.size)}</td>
                <td>
                  <FileStatusBadge status={file.processing_status} />
                </td>
                <td>
                  <ScanStatusCell file={file} />
                </td>
                <td>{formatDate(file.created_at)}</td>
                <td className="text-nowrap">
                  <ButtonGroup size="sm">
                    {onOpenDetails ? (
                      <Button variant="outline-secondary" onClick={() => onOpenDetails(file)}>
                        Детали
                      </Button>
                    ) : null}
                    {onEdit ? (
                      <Button variant="outline-secondary" onClick={() => onEdit(file)}>
                        Изменить
                      </Button>
                    ) : null}
                    <DownloadFileButton file={file} onDownload={onDownload} />
                    {onDelete ? (
                      <Button variant="outline-danger" onClick={() => onDelete(file)}>
                        Удалить
                      </Button>
                    ) : null}
                  </ButtonGroup>
                </td>
              </tr>
            ))
          )}
        </tbody>
      </Table>
    </div>
  );
}
