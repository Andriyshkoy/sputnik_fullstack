"use client";

import { Button } from "react-bootstrap";
import type { StoredFile } from "../model/types";

type DownloadFileButtonProps = {
  file: StoredFile;
  onDownload: (file: StoredFile) => void | Promise<void>;
  disabled?: boolean;
};

export function DownloadFileButton({ file, onDownload, disabled = false }: DownloadFileButtonProps) {
  return (
    <Button
      variant="outline-primary"
      size="sm"
      disabled={disabled}
      onClick={() => {
        void onDownload(file);
      }}
    >
      Скачать
    </Button>
  );
}
