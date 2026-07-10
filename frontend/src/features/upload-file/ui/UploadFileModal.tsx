"use client";

import { useId, useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Form, Modal, Spinner } from "react-bootstrap";

import type { StoredFile } from "../../../entities/file";
import { useUploadFile } from "../model/use-upload-file";

export type UploadFileModalProps = {
  show: boolean;
  onHide: () => void;
  onUploaded: (file: StoredFile) => void;
  disabled?: boolean;
};

export function UploadFileModal({
  show,
  onHide,
  onUploaded,
  disabled = false,
}: UploadFileModalProps) {
  const titleControlId = useId();
  const fileControlId = useId();
  const [fileInputKey, setFileInputKey] = useState(0);
  const { title, error, isSubmitting, setTitle, setSelectedFile, reset, submit } = useUploadFile({
    onUploaded,
    onHide,
  });
  const isDisabled = disabled || isSubmitting;

  const handleHide = () => {
    reset();
    setFileInputKey((key) => key + 1);
    onHide();
  };

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submit().then((isUploaded) => {
      if (isUploaded) {
        setFileInputKey((key) => key + 1);
      }
    });
  };

  return (
    <Modal show={show} onHide={isDisabled ? undefined : handleHide} centered>
      <Form onSubmit={handleSubmit}>
        <Modal.Header closeButton={!isDisabled}>
          <Modal.Title>Добавить файл</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          {error ? <Alert variant="danger">{error}</Alert> : null}

          <Form.Group controlId={titleControlId} className="mb-3">
            <Form.Label>Название</Form.Label>
            <Form.Control
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Например, Договор с подрядчиком"
              maxLength={255}
              disabled={isDisabled}
              required
            />
          </Form.Group>
          <Form.Group controlId={fileControlId}>
            <Form.Label>Файл</Form.Label>
            <Form.Control
              key={fileInputKey}
              type="file"
              onChange={(event) => {
                const input = event.currentTarget as HTMLInputElement;
                setSelectedFile(input.files?.[0] ?? null);
              }}
              disabled={isDisabled}
              required
            />
          </Form.Group>
        </Modal.Body>
        <Modal.Footer>
          <Button variant="outline-secondary" onClick={handleHide} disabled={isDisabled}>
            Отмена
          </Button>
          <Button type="submit" variant="primary" disabled={isDisabled}>
            {isSubmitting ? (
              <>
                <Spinner
                  as="span"
                  animation="border"
                  size="sm"
                  role="status"
                  aria-hidden="true"
                  className="me-2"
                />
                <span className="visually-hidden">Загрузка файла</span>
                Загрузка...
              </>
            ) : (
              "Сохранить"
            )}
          </Button>
        </Modal.Footer>
      </Form>
    </Modal>
  );
}
