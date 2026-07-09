"use client";

import { useEffect, useId, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Alert, Button, Form, Modal, Spinner } from "react-bootstrap";

import type { StoredFile } from "../../../entities/file";

const MAX_TITLE_LENGTH = 255;

export type EditFileTitleModalProps = {
  show: boolean;
  file: StoredFile | null;
  isSubmitting: boolean;
  onHide: () => void;
  onSubmit: (title: string) => void | Promise<void>;
  errorMessage?: string | null;
};

export function EditFileTitleModal({
  show,
  file,
  isSubmitting,
  onHide,
  onSubmit,
  errorMessage,
}: EditFileTitleModalProps) {
  const titleControlId = useId();
  const [title, setTitle] = useState("");

  useEffect(() => {
    if (show) {
      setTitle(file?.title ?? "");
    }
  }, [file?.title, show]);

  const trimmedTitle = useMemo(() => title.trim(), [title]);
  const isUnchanged = file !== null && trimmedTitle === file.title;
  const isSubmitDisabled =
    isSubmitting || file === null || trimmedTitle.length === 0 || trimmedTitle.length > MAX_TITLE_LENGTH || isUnchanged;

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (isSubmitDisabled) {
      return;
    }

    void onSubmit(trimmedTitle);
  };

  return (
    <Modal show={show} onHide={isSubmitting ? undefined : onHide} centered>
      <Form onSubmit={handleSubmit}>
        <Modal.Header closeButton={!isSubmitting}>
          <Modal.Title>Изменить название</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          {errorMessage ? <Alert variant="danger">{errorMessage}</Alert> : null}

          <Form.Group controlId={titleControlId}>
            <Form.Label>Название</Form.Label>
            <Form.Control
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={MAX_TITLE_LENGTH}
              disabled={isSubmitting || file === null}
              required
            />
            <Form.Text className="text-secondary">
              До {MAX_TITLE_LENGTH} символов.
            </Form.Text>
          </Form.Group>
        </Modal.Body>
        <Modal.Footer>
          <Button variant="outline-secondary" onClick={onHide} disabled={isSubmitting}>
            Отмена
          </Button>
          <Button type="submit" variant="primary" disabled={isSubmitDisabled}>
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
                <span className="visually-hidden">Сохранение названия</span>
                Сохранение...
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
