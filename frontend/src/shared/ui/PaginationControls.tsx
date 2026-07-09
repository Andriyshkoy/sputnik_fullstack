"use client";

import { useId } from "react";
import type { ChangeEvent } from "react";
import { Button, ButtonGroup, Form } from "react-bootstrap";

export type PaginationControlsProps = {
  limit: number;
  offset: number;
  itemsCount: number;
  isLoading: boolean;
  hasNext?: boolean;
  onPageChange: (nextOffset: number) => void;
  onLimitChange?: (limit: number) => void;
  limitOptions?: number[];
  label?: string;
  ariaLabel?: string;
};

const DEFAULT_LIMIT_OPTIONS = [10, 20, 50];

export function PaginationControls({
  limit,
  offset,
  itemsCount,
  isLoading,
  hasNext,
  onPageChange,
  onLimitChange,
  limitOptions = DEFAULT_LIMIT_OPTIONS,
  label = "Строк на странице",
  ariaLabel = "Навигация по страницам",
}: PaginationControlsProps) {
  const limitSelectId = useId();
  const safeLimit = Math.max(1, limit);
  const safeOffset = Math.max(0, offset);
  const safeItemsCount = Math.max(0, itemsCount);
  const safeLimitOptions = Array.from(
    new Set([safeLimit, ...limitOptions.filter((option) => option > 0)]),
  );
  const canGoPrevious = safeOffset > 0 && !isLoading;
  const canGoNext = !isLoading && (hasNext ?? safeItemsCount === safeLimit);
  const rangeStart = safeItemsCount === 0 ? 0 : safeOffset + 1;
  const rangeEnd = safeItemsCount === 0 ? 0 : safeOffset + safeItemsCount;

  const handlePrevious = () => {
    if (!canGoPrevious) {
      return;
    }

    onPageChange(Math.max(0, safeOffset - safeLimit));
  };

  const handleNext = () => {
    if (!canGoNext) {
      return;
    }

    onPageChange(safeOffset + safeLimit);
  };

  const handleLimitChange = (event: ChangeEvent<HTMLSelectElement>) => {
    onLimitChange?.(Number(event.currentTarget.value));
  };

  return (
    <nav
      aria-label={ariaLabel}
      className="d-flex flex-column flex-sm-row align-items-sm-center justify-content-between gap-3"
    >
      <div className="text-secondary" aria-live="polite">
        {rangeStart}-{rangeEnd}
      </div>

      <div className="d-flex flex-column flex-sm-row align-items-sm-center gap-3">
        <Form.Group controlId={limitSelectId} className="d-flex align-items-center gap-2 mb-0">
          <Form.Label className="mb-0 text-nowrap">{label}</Form.Label>
          <Form.Select
            size="sm"
            value={safeLimit}
            onChange={handleLimitChange}
            disabled={isLoading || !onLimitChange}
            aria-label={label}
          >
            {safeLimitOptions.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </Form.Select>
        </Form.Group>

        <ButtonGroup size="sm" aria-label="Переключение страниц">
          <Button
            type="button"
            variant="outline-secondary"
            onClick={handlePrevious}
            disabled={!canGoPrevious}
            aria-label="Предыдущая страница"
          >
            Назад
          </Button>
          <Button
            type="button"
            variant="outline-secondary"
            onClick={handleNext}
            disabled={!canGoNext}
            aria-label="Следующая страница"
          >
            Вперед
          </Button>
        </ButtonGroup>
      </div>
    </nav>
  );
}
