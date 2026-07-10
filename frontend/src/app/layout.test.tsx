import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import RootLayout, { generateMetadata } from "./layout";

describe("RootLayout", () => {
  it("returns the app metadata", async () => {
    await expect(generateMetadata()).resolves.toEqual({
      title: "Тестовое задание Fullstack",
      description: "Тестовое задание Fullstack",
      icons: {
        icon: "/favicon.ico",
      },
    });
  });

  it("wraps children in the Russian html shell and fluid container", async () => {
    const markup = renderToStaticMarkup(
      await RootLayout({ children: <main>Dashboard content</main> }),
    );

    expect(markup).toContain('<html lang="ru">');
    expect(markup).toContain('<div class="p-0 container-fluid">');
    expect(markup).toContain("<main>Dashboard content</main>");
  });
});
