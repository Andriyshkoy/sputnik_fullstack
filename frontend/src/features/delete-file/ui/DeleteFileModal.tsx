"use client";

import { Alert, Button, Modal, Spinner } from "react-bootstrap";

import type { StoredFile } from "../../../entities/file";

export type DeleteFileModalProps = {
  show: boolean;
  file: StoredFile | null;
  isDeleting: boolean;
  onHide: () => void;
  onConfirm: (file: StoredFile) => void | Promise<void>;
  errorMessage?: string | null;
};

export function DeleteFileModal({
  show,
  file,
  isDeleting,
  onHide,
  onConfirm,
  errorMessage,
}: DeleteFileModalProps) {
  const fileName = file?.title || file?.original_name || "выбранный файл";

  return (
    <Modal show={show} onHide={isDeleting ? undefined : onHide} centered>
      <Modal.Header closeButton={!isDeleting}>
        <Modal.Title>Удалить файл</Modal.Title>
      </Modal.Header>
      <Modal.Body>
        {errorMessage ? <Alert variant="danger">{errorMessage}</Alert> : null}
        <p className="mb-0">
          Вы действительно хотите удалить файл <strong>{fileName}</strong>? Это действие нельзя отменить.
        </p>
      </Modal.Body>
      <Modal.Footer>
        <Button variant="outline-secondary" onClick={onHide} disabled={isDeleting}>
          Отмена
        </Button>
        <Button
          variant="danger"
          onClick={() => file && onConfirm(file)}
          disabled={isDeleting || file === null}
        >
          {isDeleting ? (
            <>
              <Spinner
                as="span"
                animation="border"
                size="sm"
                role="status"
                aria-hidden="true"
                className="me-2"
              />
              <span className="visually-hidden">Удаление файла</span>
              Удаление...
            </>
          ) : (
            "Удалить"
          )}
        </Button>
      </Modal.Footer>
    </Modal>
  );
}
