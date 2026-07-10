"use client";

import type { ReactNode } from "react";
import { Alert, Button, ButtonGroup, Modal, Spinner, Table } from "react-bootstrap";

import { FileStatusBadge, ScanStatusCell } from "../../../entities/file";
import type { StoredFile } from "../../../entities/file";
import { formatDate, formatSize } from "../../../shared/lib";

export type FileDetailModalProps = {
  show: boolean;
  file: StoredFile | null;
  isLoading: boolean;
  errorMessage: string | null;
  onHide: () => void;
  onRefresh?: () => void;
  onDownload: (file: StoredFile) => void | Promise<void>;
  onEdit: (file: StoredFile) => void;
  onDelete: (file: StoredFile) => void;
};

function renderUnknownValue(value: unknown): ReactNode {
  if (value === null) {
    return <span className="text-secondary">null</span>;
  }

  if (value === undefined) {
    return <span className="text-secondary">undefined</span>;
  }

  if (typeof value === "boolean") {
    return value ? "Да" : "Нет";
  }

  if (typeof value === "object") {
    return (
      <pre className="mb-0 small text-break">
        {JSON.stringify(value, null, 2)}
      </pre>
    );
  }

  return String(value);
}

function MetadataView({ metadata }: { metadata: StoredFile["metadata_json"] }) {
  if (metadata === null) {
    return <span className="text-secondary">Метаданные ещё недоступны</span>;
  }

  const entries = Object.entries(metadata);

  if (entries.length === 0) {
    return <span className="text-secondary">Метаданные пусты</span>;
  }

  return (
    <Table bordered size="sm" responsive className="mb-0 align-middle">
      <tbody>
        {entries.map(([key, value]) => (
          <tr key={key}>
            <th className="w-25 text-nowrap">{key}</th>
            <td>{renderUnknownValue(value)}</td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

function DetailRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <tr>
      <th className="w-25 text-nowrap">{label}</th>
      <td>{children}</td>
    </tr>
  );
}

export function FileDetailModal({
  show,
  file,
  isLoading,
  errorMessage,
  onHide,
  onRefresh,
  onDownload,
  onEdit,
  onDelete,
}: FileDetailModalProps) {
  const hasFile = file !== null;

  return (
    <Modal show={show} onHide={onHide} size="lg" centered scrollable>
      <Modal.Header closeButton>
        <Modal.Title>Детали файла</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {errorMessage ? <Alert variant="danger">{errorMessage}</Alert> : null}

        {isLoading ? (
          <div className="d-flex justify-content-center py-5">
            <Spinner animation="border" role="status" aria-label="Загрузка деталей файла">
              <span className="visually-hidden">Загрузка деталей файла</span>
            </Spinner>
          </div>
        ) : file ? (
          <div className="d-flex flex-column gap-4">
            <Table bordered responsive className="mb-0 align-middle">
              <tbody>
                <DetailRow label="ID">{file.id}</DetailRow>
                <DetailRow label="Название">{file.title}</DetailRow>
                <DetailRow label="Оригинальное имя">{file.original_name}</DetailRow>
                <DetailRow label="MIME-тип">{file.mime_type}</DetailRow>
                <DetailRow label="Размер">{formatSize(file.size)}</DetailRow>
                <DetailRow label="Статус обработки">
                  <FileStatusBadge status={file.processing_status} />
                </DetailRow>
                <DetailRow label="Статус проверки">
                  <ScanStatusCell file={file} />
                </DetailRow>
                <DetailRow label="Детали проверки">
                  {file.scan_details ?? <span className="text-secondary">Нет деталей</span>}
                </DetailRow>
                <DetailRow label="Требует внимания">{file.requires_attention ? "Да" : "Нет"}</DetailRow>
                <DetailRow label="Создан">{formatDate(file.created_at)}</DetailRow>
                <DetailRow label="Обновлён">{formatDate(file.updated_at)}</DetailRow>
              </tbody>
            </Table>

            <section>
              <h3 className="h6 mb-2">Метаданные</h3>
              <MetadataView metadata={file.metadata_json} />
            </section>
          </div>
        ) : (
          <div className="py-4 text-center text-secondary">Файл не выбран</div>
        )}
      </Modal.Body>
      <Modal.Footer className="justify-content-between">
        <div>
          {onRefresh ? (
            <Button variant="outline-secondary" onClick={onRefresh} disabled={isLoading}>
              Обновить
            </Button>
          ) : null}
        </div>
        <ButtonGroup>
          <Button variant="outline-secondary" onClick={onHide}>
            Закрыть
          </Button>
          <Button variant="outline-secondary" onClick={() => file && onEdit(file)} disabled={!hasFile || isLoading}>
            Изменить
          </Button>
          <Button variant="outline-primary" onClick={() => file && onDownload(file)} disabled={!hasFile || isLoading}>
            Скачать
          </Button>
          <Button variant="outline-danger" onClick={() => file && onDelete(file)} disabled={!hasFile || isLoading}>
            Удалить
          </Button>
        </ButtonGroup>
      </Modal.Footer>
    </Modal>
  );
}
