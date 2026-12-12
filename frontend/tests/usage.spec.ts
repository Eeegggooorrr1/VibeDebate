import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

test("profile usage, YooKassa redirect and confirmed subscription", async ({
  page,
}) => {
  let pro = false;
  let statusChecks = 0;
  const paymentId = "bdc1e738-5851-4173-ac2b-cd4957e3e209";
  const confirmation = "https://yoomoney.ru/checkout/example";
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
          pro_weekly_budget_multiplier: 10,
          pro_checkout: {
            value: "2.00",
            currency: "RUB",
            duration_months: 1,
            receipt_required: true,
          },
          can_cancel_demo: false,
          days: Array.from({ length: days }, (_, i) => ({
            day: `2026-11-${String(i + 1).padStart(2, "0")}`,
            percent: i % 3 === 0 ? 4 + i : 0,
          })),
        },
      });
    }
    if (
      url.pathname.endsWith("/subscription/checkout") &&
      route.request().method() === "POST"
    ) {
      expect(route.request().postDataJSON()).toEqual({
        receipt_email: "buyer@example.com",
      });
      return route.fulfill({
        json: {
          id: paymentId,
          status: "pending",
          confirmation_url: confirmation,
        },
      });
    }
    if (url.pathname.endsWith(`/subscription/payments/${paymentId}`)) {
      pro = ++statusChecks > 1;
      return route.fulfill({
        json: { id: paymentId, status: pro ? "succeeded" : "pending" },
      });
    }
    return route.fulfill({ json: [] });
  });
  await page.route(confirmation, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "Тестовая страница ЮKassa",
    }),
  );

  await page.goto("/profile");
  const returnUrl = new URL(
    `/payments/return?payment=${paymentId}`,
    page.url(),
  );
  const offer = page.getByRole("complementary", { name: "Предложение Pro" });
  await expect(offer).toBeVisible();
  await offer.getByRole("button", { name: "Скрыть предложение" }).click();
  await page.reload();
  await expect(offer).toHaveCount(0);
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
  const plans = page.getByRole("dialog", { name: "Тарифы VibeDebate" });
  await expect(plans).toBeVisible();
  await expect(
    plans.getByText("В 10 раз больше недельный лимит"),
  ).toBeVisible();
  await expect(weekly).toHaveAttribute("value", "100");
  mkdirSync(".impeccable/review", { recursive: true });
  await plans.screenshot({
    path: ".impeccable/review/subscription-desktop.png",
  });
  await page.setViewportSize({ width: 320, height: 700 });
  await plans.screenshot({
    path: ".impeccable/review/subscription-mobile.png",
  });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(320);
  await plans
    .getByRole("textbox", { name: "Почта для чека" })
    .fill("buyer@example.com");
  await plans.getByRole("button", { name: /Оплатить 2/ }).click();
  await expect(page).toHaveURL(confirmation);
  await page.goto(returnUrl.href);
  await expect(page.getByText("Ждём подтверждения от ЮKassa.")).toBeVisible();
  await expect(
    page.getByText("Оплата подтверждена. Pro активирован."),
  ).toBeVisible();
  await page.screenshot({
    path: ".impeccable/review/payment-return-mobile.png",
  });
  await page.getByRole("link", { name: "В профиль" }).click();
  await disclosure.click();
  await expect(weekly).toHaveAttribute("value", "10");
  await expect(panel.getByText(/Pro до/)).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 720 });
  await panel.screenshot({ path: ".impeccable/review/usage-desktop.png" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(panel).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await panel.screenshot({ path: ".impeccable/review/usage-mobile.png" });
  await expect(
    panel.getByRole("button", { name: "Перейти на Free" }),
  ).toHaveCount(0);
  await expect(disclosure).toContainText("Pro");
});

test("payment return keeps the order when the session expires", async ({
  page,
}) => {
  const paymentId = "bdc1e738-5851-4173-ac2b-cd4957e3e209";
  const returnPath = `/payments/return?payment=${paymentId}`;
  let checks = 0;
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `
        import { ref } from '/node_modules/.vite/deps/vue.js';
        const authenticated = ref(true);
        export const initializeSession = async () => {};
        export const accessToken = async () => 'test';
        export const endSession = () => { authenticated.value = false; };
        export const useSession = () => ({
          authenticated,
          error: ref(''),
          login: async (target) => {
            if (target.href !== location.href) throw new Error('Missing payment return URL');
            authenticated.value = true;
          },
        });
      `,
    }),
  );
  await page.route(`**/subscription/payments/${paymentId}`, (route) =>
    ++checks === 1
      ? route.fulfill({ status: 401, json: {} })
      : route.fulfill({ json: { id: paymentId, status: "succeeded" } }),
  );
  await page.goto(returnPath);
  await expect(
    page.getByText("Войдите в аккаунт, в котором начали оплату."),
  ).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`payment=${paymentId}$`));
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(
    page.getByText("Оплата подтверждена. Pro активирован."),
  ).toBeVisible();
});

test("payment return recovers from downtime and waits for the scheduled retry", async ({
  page,
}) => {
  const paymentId = "bdc1e738-5851-4173-ac2b-cd4957e3e209";
  const confirmation = "https://yoomoney.ru/checkout/example";
  const now = new Date("2026-12-11T12:00:00Z");
  let checks = 0;
  await page.clock.install({ time: now });
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `import {ref} from '/node_modules/.vite/deps/vue.js'; const authenticated=ref(true); export const initializeSession=async()=>{}; export const accessToken=async()=> 'test'; export const endSession=()=>{}; export const useSession=()=>({authenticated,logout:async()=>{}});`,
    }),
  );
  await page.route(`**/subscription/payments/${paymentId}`, (route) => {
    checks++;
    if (checks === 1) return route.fulfill({ status: 503, json: {} });
    if (checks === 2)
      return route.fulfill({
        json: {
          id: paymentId,
          status: "created",
          retry_at: new Date(now.getTime() + 30_000).toISOString(),
        },
      });
    return route.fulfill({
      json: { id: paymentId, status: "pending", confirmation_url: confirmation },
    });
  });
  await page.goto(`/payments/return?payment=${paymentId}`);
  await expect(page.getByText(/Сервис временно недоступен/)).toBeVisible();
  await page.clock.fastForward(3000);
  await expect(page.getByText("Готовим ссылку на оплату…")).toBeVisible();
  await page.clock.fastForward(18_000);
  expect(checks).toBe(2);
  await page.clock.fastForward(12_000);
  await expect(page.getByRole("link", { name: "Продолжить оплату" })).toHaveAttribute("href", confirmation);
});
