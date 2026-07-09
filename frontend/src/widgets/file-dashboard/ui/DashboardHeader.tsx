import { Button, Card, Spinner } from "react-bootstrap";

type DashboardHeaderProps = {
  isRefreshing: boolean;
  onRefresh: () => void;
  onOpenUpload: () => void;
};

export function DashboardHeader({
  isRefreshing,
  onRefresh,
  onOpenUpload,
}: DashboardHeaderProps) {
  return (
    <Card className="shadow-sm border-0 mb-4">
      <Card.Body className="p-4">
        <div className="d-flex justify-content-between align-items-start gap-3 flex-wrap">
          <div>
            <h1 className="h3 mb-2">Управление файлами</h1>
            <p className="text-secondary mb-0">
              Загрузка файлов, просмотр статусов обработки и ленты алертов.
            </p>
          </div>
          <div className="d-flex gap-2">
            <Button variant="outline-secondary" onClick={onRefresh} disabled={isRefreshing}>
              {isRefreshing ? (
                <>
                  <Spinner
                    as="span"
                    animation="border"
                    size="sm"
                    role="status"
                    aria-hidden="true"
                    className="me-2"
                  />
                  Обновление...
                </>
              ) : (
                "Обновить"
              )}
            </Button>
            <Button variant="primary" onClick={onOpenUpload}>
              Добавить файл
            </Button>
          </div>
        </div>
      </Card.Body>
    </Card>
  );
}
