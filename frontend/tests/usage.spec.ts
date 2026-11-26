import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

test("profile usage periods and demo subscription management", async ({
  page,
}) => {
  let pro = false;
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `import {ref} from '/node_modules/.vite/deps/vue.js'; const authenticated=ref(true); export const initializeSession=async()=>{}; export const accessToken=async()=> 'test'; export const endSession=()=>{}; export const useSession=()=>({authenticated,logout:async()=>{}});`,
    }),
  );

  await page.route("**/api/v1/**", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/me"))
      return route.fulfill({
        json: {
          id: "u",
          display_name: "Тестовый профиль",
          onboarding_completed: true,
          interests: [],
          goals: [],
          preferred_difficulty: 1,
          level: "beginner",
        },
      });
    if (url.pathname.endsWith("/usage")) {
      const days = url.searchParams.get("period") === "month" ? 30 : 7;
      return route.fulfill({
        json: {
          plan: pro ? "pro" : "free",
          expires_at: pro ? "2026-12-20T10:00:00Z" : null,
          weekly_percent: pro ? 10 : 100,
          limit_reached: !pro,
          resets_at: "2026-11-23T00:00:00Z",
          days: Array.from({ length: days }, (_, i) => ({
            day: `2026-11-${String(i + 1).padStart(2, "0")}`,
            percent: i % 3 === 0 ? 4 + i : 0,
          })),
        },
      });
    }
    if (
      url.pathname.endsWith("/subscription/demo") &&
      route.request().method() === "POST"
    ) {
      pro = true;
      return route.fulfill({ status: 204 });
    }
    if (
      url.pathname.endsWith("/subscription") &&
      route.request().method() === "DELETE"
    ) {
      pro = false;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/profile");
  const disclosure = page.getByRole("button", { name: /^Подписка и расход/ });
  await expect(disclosure).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator(".usage-panel")).toHaveCount(0);
  await disclosure.click();
  await expect(disclosure).toHaveAttribute("aria-expanded", "true");
  const panel = page.getByRole("region", { name: "Подписка и расход" });
  const bars = panel
    .getByRole("group", { name: "Расход по дням" })
    .getByRole("button");
  const weekly = panel.getByRole("progressbar", { name: "Недельный лимит" });
  await expect(weekly).toHaveAttribute("value", "100");
  await expect(
    panel.getByText("Недельный лимит исчерпан", { exact: true }),
  ).toBeVisible();
  await expect(bars).toHaveCount(7);
  await panel.getByRole("button", { name: "Месяц" }).click();
  await expect(bars).toHaveCount(30);
  await bars.first().click();
  await expect(panel.getByText(/4% недельного лимита/)).toBeVisible();

  await page
    .getByRole("navigation", { name: "Основная навигация" })
    .getByRole("button", { name: "Подключить Pro" })
    .click();
  await expect(weekly).toHaveAttribute("value", "10");
  await expect(panel.getByText(/Pro до/)).toBeVisible();
  mkdirSync(".impeccable/review", { recursive: true });
  await panel.screenshot({ path: ".impeccable/review/usage-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await panel.screenshot({ path: ".impeccable/review/usage-mobile.png" });
  await panel.getByRole("button", { name: "Перейти на Free" }).click();
  await expect(weekly).toHaveAttribute("value", "100");
  await expect(disclosure).toContainText("Free");
});
