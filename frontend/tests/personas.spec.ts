import { test, expect } from "@playwright/test";
import { readFileSync, mkdirSync } from "node:fs";

test("persona catalog, keyboard difficulty slider and two simpleton modes", async ({
  page,
}) => {
  const seed = JSON.parse(
    readFileSync("../backend/vibedebate/seed/catalog.json", "utf8"),
  );
  const personas = seed
    .filter((row: any) => row.model.endsWith("OpponentPersona"))
    .map((row: any) => ({
      id: row.id,
      ...row.fields,
      difficulty_labels: row.fields.base_prompt_config.difficulty_labels,
    }));
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `import {ref} from '/node_modules/.vite/deps/vue.js'; const authenticated=ref(true); export const initializeSession=async()=>{}; export const accessToken=async()=> 'test'; export const endSession=()=>{}; export const useSession=()=>({authenticated,logout:async()=>{}});`,
    }),
  );
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/me"))
      return route.fulfill({
        json: {
          id: "u",
          display_name: "Test",
          onboarding_completed: true,
          interests: [],
          goals: [],
          level: "beginner",
          preferred_difficulty: 1,
        },
      });
    if (path.endsWith("/opponents")) return route.fulfill({ json: personas });
    if (path.endsWith("/categories"))
      return route.fulfill({ json: [{ id: "cat", name: "Философия" }] });
    if (path.endsWith("/topics"))
      return route.fulfill({
        json: [
          {
            id: "topic",
            title: "Свобода воли",
            description: "",
            default_positions: ["Свобода существует"],
          },
        ],
      });
    return route.fulfill({ status: 404, json: {} });
  });
  await page.goto("/debates/new");
  await page.getByRole("link", { name: /Продвинутый/ }).click();
  const next = page.getByRole("button", { name: "Продолжить", exact: true });
  await next.click();
  await page.getByRole("button", { name: "Свобода воли", exact: true }).click();
  await next.click();
  await page
    .getByRole("button", { name: "Свобода существует", exact: true })
    .click();
  await next.click();
  await expect(page.locator(".persona-choice")).toHaveCount(8);
  await expect
    .poll(() =>
      page
        .locator(".persona-choice img")
        .evaluateAll((images) =>
          images.every(
            (image) =>
              (image as HTMLImageElement).complete &&
              (image as HTMLImageElement).naturalWidth > 0,
          ),
        ),
    )
    .toBe(true);
  await expect(page.locator(".wizard-step")).toHaveCSS("filter", "none");
  mkdirSync(".impeccable/review", { recursive: true });
  await page.screenshot({
    path: ".impeccable/review/persona-catalog-desktop.png",
    fullPage: true,
  });
  await expect(
    page.getByRole("button", { name: /^Базовый оппонент/ }),
  ).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: /^Мартин Хайдеггер/ }).click();
  await next.click();
  const slider = page.getByRole("slider", { name: "Сложность", exact: true });
  await slider.focus();
  await slider.press("End");
  await expect(slider).toHaveAttribute("aria-valuetext", "Высокая");
  await slider.press("ArrowLeft");
  await expect(slider).toHaveAttribute("aria-valuetext", "Средняя");
  await slider.press("Home");
  await expect(slider).toHaveAttribute("aria-valuetext", "Начальная");
  mkdirSync(".impeccable/review", { recursive: true });
  await expect(page.locator(".wizard-step")).toHaveCSS("filter", "none");
  await page.screenshot({
    path: ".impeccable/review/persona-slider-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Назад", exact: true }).click();
  await page.getByRole("button", { name: /^Простак/ }).click();
  await next.click();
  await expect(slider).toHaveAttribute("max", "1");
  await slider.focus();
  await slider.press("End");
  await expect(slider).toHaveAttribute("aria-valuetext", "Непробиваемый");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(slider).toBeVisible();
  await expect(page.locator(".wizard-step")).toHaveCSS("filter", "none");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: ".impeccable/review/persona-slider-mobile.png",
    fullPage: true,
  });
});
