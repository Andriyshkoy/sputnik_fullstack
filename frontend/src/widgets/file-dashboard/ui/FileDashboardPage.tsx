"use client";

import { useState } from "react";
import { Alert, Badge, Button, Card, Col, Container, Row } from "react-bootstrap";

import { AlertsTable } from "../../../entities/alert";
import { FilesTable } from "../../../entities/file";
import type { StoredFile } from "../../../entities/file";
import { DeleteFileModal } from "../../../features/delete-file";
import { EditFileTitleModal } from "../../../features/edit-file-title";
import { FileDetailModal } from "../../../features/file-detail";
import { useFileDashboard } from "../../../features/refresh-dashboard";
import { UploadFileModal } from "../../../features/upload-file";
import { PaginationControls } from "../../../shared/ui";
import { DashboardHeader } from "./DashboardHeader";

export function FileDashboardPage() {
  const [showUploadModal, setShowUploadModal] = useState(false);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<StoredFile | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<StoredFile | null>(null);
  const {
    files,
    alerts,
    isFilesLoading,
    isAlertsLoading,
    isRefreshing,
    filesErrorMessage,
    alertsErrorMessage,
    mutationErrorMessage,
    filesLimit,
    filesOffset,
    filesHasNext,
    alertsLimit,
    alertsOffset,
    alertsHasNext,
    selectedFile,
    isFileDetailLoading,
    isUpdatingFileTitle,
    isDeletingFile,
    fileDetailErrorMessage,
    refresh,
    handleFileUploaded,
    downloadFile,
    setErrorMessage,
    setFilesPage,
    setFilesLimit,
    setAlertsPage,
    setAlertsLimit,
    openFileDetails,
    closeFileDetails,
    refreshSelectedFile,
    updateSelectedFileTitle,
    deleteSelectedFile,
    deleteFileFromList,
  } = useFileDashboard();

  const detailModalVisible =
    isDetailModalOpen && (selectedFile !== null || isFileDetailLoading || fileDetailErrorMessage !== null);
  const editModalFile = editTarget && selectedFile?.id === editTarget.id ? selectedFile : editTarget;
  const deleteModalFile =
    deleteTarget && selectedFile?.id === deleteTarget.id ? selectedFile : deleteTarget;

  const handleOpenDetails = (fileOrId: StoredFile | string) => {
    setIsDetailModalOpen(true);
    void openFileDetails(fileOrId);
  };

  const handleCloseDetails = () => {
    setIsDetailModalOpen(false);
    closeFileDetails();
  };

  const handleOpenEditModal = (file: StoredFile) => {
    setEditTarget(file);

    if (selectedFile?.id === file.id) {
      setIsEditModalOpen(true);
      return;
    }

    void openFileDetails(file).then(() => {
      setIsEditModalOpen(true);
    });
  };

  const handleSubmitTitle = async (title: string) => {
    const isUpdated = await updateSelectedFileTitle(title);

    if (isUpdated) {
      setIsEditModalOpen(false);
      setEditTarget(null);
    }
  };

  const handleOpenDeleteModal = (file: StoredFile) => {
    setDeleteTarget(file);
  };

  const handleConfirmDelete = async (file: StoredFile) => {
    const isSelectedTarget = selectedFile?.id === file.id;
    const isDeleted = isSelectedTarget ? await deleteSelectedFile() : await deleteFileFromList(file);

    if (isDeleted) {
      setDeleteTarget(null);
    }
  };

  return (
    <Container fluid className="py-4 px-4 bg-light min-vh-100">
      <Row className="justify-content-center">
        <Col xxl={10} xl={11}>
          <DashboardHeader
            isRefreshing={isRefreshing}
            onRefresh={() => void refresh()}
            onOpenUpload={() => setShowUploadModal(true)}
          />

          {mutationErrorMessage ? (
            <Alert
              variant="danger"
              className="shadow-sm"
              dismissible
              onClose={() => setErrorMessage(null)}
            >
              {mutationErrorMessage}
            </Alert>
          ) : null}

          <Card className="shadow-sm border-0 mb-4">
            <Card.Header className="bg-white border-0 pt-4 px-4">
              <div className="d-flex justify-content-between align-items-center">
                <h2 className="h5 mb-0">Файлы</h2>
                <Badge bg="secondary">{files.length}</Badge>
              </div>
            </Card.Header>
            <Card.Body className="px-4 pb-4">
              {filesErrorMessage ? <Alert variant="danger">{filesErrorMessage}</Alert> : null}
              <FilesTable
                files={files}
                isLoading={isFilesLoading}
                onOpenDetails={handleOpenDetails}
                onEdit={handleOpenEditModal}
                onDelete={handleOpenDeleteModal}
                onDownload={downloadFile}
                emptyAction={
                  <Button variant="primary" size="sm" onClick={() => setShowUploadModal(true)}>
                    Добавить файл
                  </Button>
                }
              />
              <div className="mt-3">
                <PaginationControls
                  limit={filesLimit}
                  offset={filesOffset}
                  itemsCount={files.length}
                  isLoading={isFilesLoading}
                  hasNext={filesHasNext}
                  onPageChange={setFilesPage}
                  onLimitChange={setFilesLimit}
                  ariaLabel="Навигация по файлам"
                />
              </div>
            </Card.Body>
          </Card>

          <Card className="shadow-sm border-0">
            <Card.Header className="bg-white border-0 pt-4 px-4">
              <div className="d-flex justify-content-between align-items-center">
                <h2 className="h5 mb-0">Алерты</h2>
                <Badge bg="secondary">{alerts.length}</Badge>
              </div>
            </Card.Header>
            <Card.Body className="px-4 pb-4">
              {alertsErrorMessage ? <Alert variant="danger">{alertsErrorMessage}</Alert> : null}
              <AlertsTable
                alerts={alerts}
                isLoading={isAlertsLoading}
                onOpenFile={handleOpenDetails}
              />
              <div className="mt-3">
                <PaginationControls
                  limit={alertsLimit}
                  offset={alertsOffset}
                  itemsCount={alerts.length}
                  isLoading={isAlertsLoading}
                  hasNext={alertsHasNext}
                  onPageChange={setAlertsPage}
                  onLimitChange={setAlertsLimit}
                  ariaLabel="Навигация по алертам"
                />
              </div>
            </Card.Body>
          </Card>
        </Col>
      </Row>

      <UploadFileModal
        show={showUploadModal}
        onHide={() => setShowUploadModal(false)}
        onUploaded={handleFileUploaded}
        onError={setErrorMessage}
        disabled={isRefreshing}
      />
      <FileDetailModal
        show={detailModalVisible}
        file={selectedFile}
        isLoading={isFileDetailLoading}
        errorMessage={fileDetailErrorMessage}
        onHide={handleCloseDetails}
        onRefresh={() => void refreshSelectedFile()}
        onDownload={downloadFile}
        onEdit={handleOpenEditModal}
        onDelete={handleOpenDeleteModal}
      />
      <EditFileTitleModal
        show={isEditModalOpen}
        file={editModalFile}
        isSubmitting={isUpdatingFileTitle}
        onHide={() => {
          setIsEditModalOpen(false);
          setEditTarget(null);
        }}
        onSubmit={handleSubmitTitle}
        errorMessage={mutationErrorMessage}
      />
      <DeleteFileModal
        show={deleteTarget !== null}
        file={deleteModalFile}
        isDeleting={isDeletingFile}
        onHide={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        errorMessage={mutationErrorMessage}
      />
    </Container>
  );
}
