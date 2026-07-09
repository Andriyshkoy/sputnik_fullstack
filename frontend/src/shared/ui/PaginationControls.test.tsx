import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PaginationControls } from "./PaginationControls";

describe("PaginationControls", () => {
  it("renders the current range without a total count", () => {
    render(
      <PaginationControls
        limit={10}
        offset={20}
        itemsCount={7}
        isLoading={false}
        onPageChange={vi.fn()}
      />,
    );

    expect(screen.getByText("21-27")).toBeInTheDocument();
  });

  it("disables previous on the first page", () => {
    render(
      <PaginationControls
        limit={10}
        offset={0}
        itemsCount={10}
        isLoading={false}
        onPageChange={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "Предыдущая страница" })).toBeDisabled();
  });

  it("disables next when hasNext is false", () => {
    render(
      <PaginationControls
        limit={10}
        offset={10}
        itemsCount={10}
        isLoading={false}
        hasNext={false}
        onPageChange={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "Следующая страница" })).toBeDisabled();
  });

  it("calls the limit change callback with the selected numeric value", () => {
    const onLimitChange = vi.fn();

    render(
      <PaginationControls
        limit={10}
        offset={0}
        itemsCount={10}
        isLoading={false}
        onPageChange={vi.fn()}
        onLimitChange={onLimitChange}
      />,
    );

    fireEvent.change(screen.getByRole("combobox", { name: "Строк на странице" }), {
      target: { value: "20" },
    });

    expect(onLimitChange).toHaveBeenCalledWith(20);
  });
});
