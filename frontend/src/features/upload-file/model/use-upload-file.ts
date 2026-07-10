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
  onHide: () => void;
};

export type UseUploadFileResult = {
  title: string;
  selectedFile: File | null;
  error: string | null;
  isSubmitting: boolean;
  setTitle: (title: string) => void;
  setSelectedFile: (file: File | null) => void;
  reset: () => void;
  submit: () => Promise<boolean>;
};

export function useUploadFile({ onUploaded, onHide }: UseUploadFileOptions): UseUploadFileResult {
  const [title, setTitle] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const reset = useCallback(() => {
    setTitle("");
    setSelectedFile(null);
    setError(null);
  }, []);

  const submit = useCallback(async () => {
    if (isSubmitting) {
      return false;
    }

    const trimmedTitle = title.trim();

    if (!trimmedTitle || !selectedFile) {
      setError(EMPTY_FORM_MESSAGE);
      return false;
    }

    if (trimmedTitle.length > MAX_TITLE_LENGTH) {
      setError("Название не должно быть длиннее 255 символов");
      return false;
    }

    setError(null);
    setIsSubmitting(true);

    try {
      const file = await createFile({
        title: trimmedTitle,
        file: selectedFile,
      });

      reset();
      onHide();
      onUploaded(file);
      return true;
    } catch (error) {
      setError(getApiErrorMessage(error, UPLOAD_ERROR_MESSAGE));
      return false;
    } finally {
      setIsSubmitting(false);
    }
  }, [isSubmitting, onHide, onUploaded, reset, selectedFile, title]);

  return {
    title,
    selectedFile,
    error,
    isSubmitting,
    setTitle,
    setSelectedFile,
    reset,
    submit,
  };
}
