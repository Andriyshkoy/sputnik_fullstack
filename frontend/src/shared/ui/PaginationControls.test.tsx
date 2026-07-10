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

  it("renders an empty sanitized range and custom positive limit options", () => {
    render(
      <PaginationControls
        limit={0}
        offset={-10}
        itemsCount={-1}
        isLoading={false}
        limitOptions={[-5, 0, 5, 5]}
        label="Размер страницы"
        ariaLabel="Пагинация файлов"
        onPageChange={vi.fn()}
        onLimitChange={vi.fn()}
      />,
    );

    expect(screen.getByRole("navigation", { name: "Пагинация файлов" })).toBeInTheDocument();
    expect(screen.getByText("0-0")).toBeInTheDocument();

    const select = screen.getByRole("combobox", { name: "Размер страницы" }) as HTMLSelectElement;
    expect(select).toHaveValue("1");
    expect(Array.from(select.options, (option) => option.value)).toEqual(["1", "5"]);
  });

  it("disables previous on the first page and does not request a page change", () => {
    const onPageChange = vi.fn();

    render(
      <PaginationControls
        limit={10}
        offset={0}
        itemsCount={10}
        isLoading={false}
        onPageChange={onPageChange}
      />,
    );

    const previousButton = screen.getByRole("button", { name: "Предыдущая страница" });
    expect(previousButton).toBeDisabled();
    fireEvent.click(previousButton);
    expect(onPageChange).not.toHaveBeenCalled();
  });

  it("disables next when hasNext is false and does not request a page change", () => {
    const onPageChange = vi.fn();

    render(
      <PaginationControls
        limit={10}
        offset={10}
        itemsCount={10}
        isLoading={false}
        hasNext={false}
        onPageChange={onPageChange}
      />,
    );

    const nextButton = screen.getByRole("button", { name: "Следующая страница" });
    expect(nextButton).toBeDisabled();
    fireEvent.click(nextButton);
    expect(onPageChange).not.toHaveBeenCalled();
  });

  it("moves to the previous and next offsets when navigation is available", () => {
    const onPageChange = vi.fn();

    render(
      <PaginationControls
        limit={10}
        offset={20}
        itemsCount={10}
        isLoading={false}
        hasNext
        onPageChange={onPageChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Предыдущая страница" }));
    fireEvent.click(screen.getByRole("button", { name: "Следующая страница" }));

    expect(onPageChange).toHaveBeenNthCalledWith(1, 10);
    expect(onPageChange).toHaveBeenNthCalledWith(2, 30);
  });

  it("keeps next available when the current page is full and hasNext is omitted", () => {
    const onPageChange = vi.fn();

    render(
      <PaginationControls
        limit={10}
        offset={0}
        itemsCount={10}
        isLoading={false}
        onPageChange={onPageChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Следующая страница" }));

    expect(onPageChange).toHaveBeenCalledWith(10);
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

  it("disables the limit selector when no limit change callback is provided", () => {
    render(
      <PaginationControls
        limit={10}
        offset={0}
        itemsCount={10}
        isLoading={false}
        onPageChange={vi.fn()}
      />,
    );

    expect(screen.getByRole("combobox", { name: "Строк на странице" })).toBeDisabled();
  });
});
