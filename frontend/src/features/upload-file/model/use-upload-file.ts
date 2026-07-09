"use client";

import { useCallback, useState } from "react";

import { createFile } from "../../../entities/file";
import type { StoredFile } from "../../../entities/file";
import { getApiErrorMessage } from "../../../shared/api";

const MAX_TITLE_LENGTH = 255;
const EMPTY_FORM_MESSAGE = "Укажите название и выберите файл";
const UPLOAD_ERROR_MESSAGE = "Не удалось загрузить файл";

export type UseUploadFileOptions = {
  onUploaded: (file: StoredFile) => void;
  onError: (message: string) => void;
  onHide: () => void;
};

export type UseUploadFileResult = {
  title: string;
  selectedFile: File | null;
  isSubmitting: boolean;
  setTitle: (title: string) => void;
  setSelectedFile: (file: File | null) => void;
  submit: () => Promise<boolean>;
};

export function useUploadFile({
  onUploaded,
  onError,
  onHide,
}: UseUploadFileOptions): UseUploadFileResult {
  const [title, setTitle] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = useCallback(async () => {
    if (isSubmitting) {
      return false;
    }

    const trimmedTitle = title.trim();

    if (!trimmedTitle || !selectedFile) {
      onError(EMPTY_FORM_MESSAGE);
      return false;
    }

    if (trimmedTitle.length > MAX_TITLE_LENGTH) {
      onError("Название не должно быть длиннее 255 символов");
      return false;
    }

    setIsSubmitting(true);

    try {
      const file = await createFile({
        title: trimmedTitle,
        file: selectedFile,
      });

      setTitle("");
      setSelectedFile(null);
      onHide();
      onUploaded(file);
      return true;
    } catch (error) {
      onError(getApiErrorMessage(error, UPLOAD_ERROR_MESSAGE));
      return false;
    } finally {
      setIsSubmitting(false);
    }
  }, [isSubmitting, onError, onHide, onUploaded, selectedFile, title]);

  return {
    title,
    selectedFile,
    isSubmitting,
    setTitle,
    setSelectedFile,
    submit,
  };
}
