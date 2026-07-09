import { describe, expect, it } from "vitest";

import type { StoredFile } from "../../../entities/file";
import { addUploadedFileToFirstPage } from "./use-file-dashboard";

function makeFile(id: string): StoredFile {
  return {
    id,
    title: `File ${id}`,
    original_name: `${id}.txt`,
    mime_type: "text/plain",
    size: 100,
    processing_status: "uploaded",
    scan_status: null,
    scan_details: null,
    metadata_json: null,
    requires_attention: false,
    created_at: "2026-01-01T00:00:00.000Z",
    updated_at: "2026-01-01T00:00:00.000Z",
  };
}

describe("addUploadedFileToFirstPage", () => {
  it("puts the uploaded file first and keeps the list within the page limit", () => {
    const uploadedFile = makeFile("uploaded");

    expect(
      addUploadedFileToFirstPage([makeFile("a"), makeFile("b"), makeFile("c")], uploadedFile, 3),
    ).toEqual([uploadedFile, makeFile("a"), makeFile("b")]);
  });

  it("removes an existing copy of the uploaded file before slicing", () => {
    const uploadedFile = makeFile("b");

    expect(
      addUploadedFileToFirstPage([makeFile("a"), makeFile("b"), makeFile("c")], uploadedFile, 3),
    ).toEqual([uploadedFile, makeFile("a"), makeFile("c")]);
  });
});
