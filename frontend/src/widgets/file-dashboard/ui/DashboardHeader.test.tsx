import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DashboardHeader } from "./DashboardHeader";

describe("DashboardHeader", () => {
  it("renders dashboard actions and calls their handlers", () => {
    const onRefresh = vi.fn();
    const onOpenUpload = vi.fn();

    render(
      <DashboardHeader
        isRefreshing={false}
        onRefresh={onRefresh}
        onOpenUpload={onOpenUpload}
      />,
    );

    expect(screen.getByRole("heading", { name: "Управление файлами" })).toBeInTheDocument();
    expect(
      screen.getByText("Загрузка файлов, просмотр статусов обработки и ленты алертов."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    fireEvent.click(screen.getByRole("button", { name: "Добавить файл" }));

    expect(onRefresh).toHaveBeenCalledTimes(1);
    expect(onOpenUpload).toHaveBeenCalledTimes(1);
  });

  it("disables refresh and shows progress while refreshing", () => {
    render(
      <DashboardHeader
        isRefreshing
        onRefresh={vi.fn()}
        onOpenUpload={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: /Обновление/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Добавить файл" })).toBeEnabled();
  });
});
