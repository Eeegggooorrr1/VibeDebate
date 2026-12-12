import { mkdirSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { createChallenge, pbkdf2 } from "altcha/lib";

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Math.random = () => 0;
  });
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `
        import { ref } from '/node_modules/.vite/deps/vue.js';
        const authenticated = ref(false);
        export const initializeSession = async () => {};
        export const accessToken = async () => { throw Error('Unexpected authorization'); };
        export const endSession = () => {};
        export const useSession = () => ({
          authenticated,
          error: ref(''),
          register: async () => {
            location.assign('/guest-auth-test');
            await new Promise(() => {});
          },
        });
      `,
    }),
  );
  await page.route("**/guest-auth-test", (route) =>
    route.fulfill({
      contentType: "text/html; charset=utf-8",
      body: "<h1>Регистрация</h1>",
    }),
  );
  mkdirSync(".impeccable/review", { recursive: true });
});

test("restoring the landing page after registration re-enables both buttons", async ({
  page,
}) => {
  await page.route("**/guest-auth-test", (route) => route.fulfill({ status: 204 }));
  await page.goto("/");
  const register = page.getByRole("button", { name: "Создать аккаунт" });
  const login = page.getByRole("button", { name: "Войти" });
  await register.click();
  await expect(register).toBeDisabled();
  await expect(login).toBeDisabled();

  await page.evaluate(() => {
    window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
  });

  await expect(register).toBeEnabled();
  await expect(login).toBeEnabled();
});

test("a visitor gets one model reply and can register from the demo", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const question =
    "Как вы считаете, должно ли высшее образование быть бесплатным?";
  const first = "Да, так доход семьи не будет определять возможности студента.";
  const second =
    "Списки поступающих всё равно можно формировать по результатам экзаменов.";
  let requests = 0;
  await page.route("**/api/v1/guest/debate/reply", (route) => {
    requests++;
    expect(route.request().headers()).not.toHaveProperty("authorization");
    expect(route.request().postDataJSON()).toEqual({
      question,
      argument: first,
    });
    if (requests === 1) {
      return route.fulfill({
        status: 422,
        json: { error: { code: "ai_content_blocked" } },
      });
    }
    if (requests === 2) return route.fulfill({ status: 503, json: {} });
    return route.fulfill({
      json: {
        reply:
          "А кто оплатит дополнительные места, если желающих станет больше?",
      },
    });
  });

  await page.goto("/");
  const chat = page.getByRole("region", { name: "Гостевой чат" });
  await expect(chat.getByText(question)).toBeVisible();
  const input = chat.getByRole("textbox", { name: "Ваш аргумент" });
  const send = chat.getByRole("button", { name: "Отправить" });
  await expect(send).toBeDisabled();
  await page.screenshot({
    path: ".impeccable/review/guest-desktop.png",
    animations: "disabled",
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(input).toBeInViewport();
  await page.screenshot({
    path: ".impeccable/review/guest-opening-mobile.png",
    animations: "disabled",
  });
  await page.setViewportSize({ width: 1440, height: 900 });

  await input.fill(first);
  await input.press("Enter");
  const refusal = page.getByRole("dialog", { name: "Запрос отклонён" });
  await expect(refusal.getByRole("alert")).toContainText(
    "ограничен правилами сервиса",
  );
  await expect(chat.getByRole("alert")).toHaveCount(0);
  await page.screenshot({
    path: ".impeccable/review/guest-refusal-desktop.png",
    animations: "disabled",
  });
  await refusal.getByRole("button", { name: "Понятно" }).click();
  await expect(refusal).toBeHidden();
  await expect(input).toHaveValue(first);
  await send.click();
  await expect(chat.getByRole("alert")).toContainText(
    "Не удалось получить ответ",
  );
  await expect(input).toHaveValue(first);
  await send.click();
  await expect(
    chat.getByText(
      "А кто оплатит дополнительные места, если желающих станет больше?",
    ),
  ).toBeVisible();
  await expect(chat.getByRole("button", { name: "Узнать" })).toHaveCount(0);

  await input.fill(second);
  await send.click();
  await expect(chat.getByText(second)).toBeVisible();
  await expect(chat.getByText(/ошибки и неточности/)).toBeVisible();
  await expect(input).toHaveCount(0);
  expect(requests).toBe(3);
  await page.screenshot({
    path: ".impeccable/review/guest-finish-desktop.png",
    animations: "disabled",
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/guest-mobile.png",
    fullPage: true,
    animations: "disabled",
  });

  await chat.getByRole("button", { name: "Узнать" }).click();
  await expect(page).toHaveURL(/guest-auth-test$/);
  await expect(
    page.getByRole("heading", { name: "Регистрация" }),
  ).toBeVisible();
});

test("the browser solves ALTCHA only when the server asks", async ({
  page,
}) => {
  const challenge = await createChallenge({
    algorithm: "PBKDF2/SHA-256",
    cost: 1000,
    counter: 100,
    keyPrefixLength: 16,
    deriveKey: pbkdf2.deriveKey,
    hmacSignatureSecret: "browser-test-signing-key",
  });
  let submissions = 0;
  let proofsRequested = 0;
  await page.route("**/api/v1/guest/debate/challenge", async (route) => {
    proofsRequested++;
    await route.fulfill({ json: challenge });
  });
  await page.route("**/api/v1/guest/debate/reply", async (route) => {
    submissions++;
    const body = route.request().postDataJSON();
    expect(body.argument).toBe(
      "Сначала стоит попробовать этот подход в одном городе.",
    );
    if (submissions === 1) {
      expect(body.proof).toBeUndefined();
      await route.fulfill({
        status: 403,
        json: { error: { code: "guest_challenge_required" } },
      });
      return;
    }

    const proof = JSON.parse(
      Buffer.from(body.proof, "base64").toString("utf8"),
    );
    expect(proof.challenge).toEqual(challenge);
    expect(proof.solution.counter).toBe(100);
    await route.fulfill({ json: { reply: "А как выберете город?" } });
  });

  await page.goto("/");
  expect(proofsRequested).toBe(0);
  const input = page.getByRole("textbox", { name: "Ваш аргумент" });
  await input.fill("Сначала стоит попробовать этот подход в одном городе.");
  await input.press("Enter");
  await expect(page.getByText("А как выберете город?")).toBeVisible();
  expect(submissions).toBe(2);
  expect(proofsRequested).toBe(1);
});

test("the daily budget fallback keeps the argument visible", async ({
  page,
}) => {
  await page.route("**/api/v1/guest/debate/reply", (route) =>
    route.fulfill({
      status: 429,
      json: { error: { code: "guest_daily_budget_exhausted" } },
    }),
  );
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  const chat = page.getByRole("region", { name: "Гостевой чат" });
  const input = chat.getByRole("textbox", { name: "Ваш аргумент" });
  const argument = "Так больше людей смогут поступить в университет.";
  await input.fill(argument);
  await input.press("Enter");
  await expect(chat.getByText(argument)).toBeVisible();
  await expect(chat.getByRole("status")).toHaveText(
    "Пробные ответы на сегодня закончились.",
  );
  const registration = chat.getByRole("button", {
    name: "Продолжить с аккаунтом",
  });
  await expect(registration).toBeFocused();
  await expect(input).toHaveCount(0);
  await page.screenshot({
    path: ".impeccable/review/guest-budget-desktop.png",
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/guest-budget-mobile.png",
    fullPage: true,
  });
  await registration.click();
  await expect(page).toHaveURL(/guest-auth-test$/);
});
