import { expect, test } from "@playwright/test";

test("monitoring shows dollars by day, model and account", async ({ page }) => {
  const day = "2026-12-01";
  const directions = {
    active_users: 1,
    registrations: 1,
    debates: 1,
    chats: 1,
    messages: 2,
    mastered_chats: 0,
    analyses: 0,
    analysis_failures: 0,
  };
  const totals = {
    requests: 2,
    completed: 2,
    failed: 0,
    blocked: 0,
    cancelled: 0,
    input_tokens: 2000,
    output_tokens: 400,
    cached_input_tokens: 0,
    reasoning_tokens: 0,
    usage_reported: 2,
    p95_latency_ms: 500,
    cost_usd: "0.07",
  };
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `
        import { ref } from '/node_modules/.vite/deps/vue.js';
        const authenticated = ref(true);
        export const initializeSession = async () => {};
        export const accessToken = async () => 'test';
        export const endSession = () => {};
        export const useSession = () => ({ authenticated });
      `,
    }),
  );
  await page.route("**/api/v1/**", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/topics/categories"))
      return route.fulfill({ json: [] });
    if (url.pathname.endsWith("/me"))
      return route.fulfill({
        json: {
          id: "owner",
          display_name: "Тест",
          level: "beginner",
          interests: [],
          goals: [],
          preferred_difficulty: 1,
          onboarding_completed: true,
          roles: ["admin"],
        },
      });
    if (url.pathname.endsWith("/admin/dashboard"))
      return route.fulfill({
        json: {
          totals: directions,
          days: [{ day, ...directions }],
          issues: [],
        },
      });
    if (url.pathname.endsWith("/admin/usage")) {
      expect(url.searchParams.get("sort")).toBe("cost");
      expect(url.searchParams.get("group_by")).toBe("model");
      return route.fulfill({
        json: {
          totals,
          days: [{ day, ...totals }],
          groups: [
            { ...totals, key: "deepseek-v4-pro", cost_usd: "0.06" },
            { ...totals, key: "deepseek-flash", cost_usd: "0.01" },
          ],
          costs: [],
          options: { operation: [], provider: [], model: [], status: [] },
        },
      });
    }
    if (url.pathname.endsWith("/admin/users")) {
      expect(url.searchParams.get("sort")).toBe("cost");
      return route.fulfill({
        json: {
          total: 1,
          items: [
            {
              id: "account",
              display_name: "Тестовый пользователь",
              status: "active",
              created_at: `${day}T00:00:00Z`,
              last_request_at: null,
              requests: 2,
              tokens: 2400,
              cost_usd: "0.07",
              chats: 1,
              signals: [],
            },
          ],
        },
      });
    }
    return route.fulfill({ status: 404, json: {} });
  });
  await page.goto("/admin");
  const chart = page.locator("article").filter({
    has: page.getByRole("heading", { name: "Расход на модели" }),
  });
  await expect(chart.locator("strong")).toContainText("0,07");
  await expect(page.getByRole("row", { name: /DeepSeek Pro/ })).toContainText(
    "0,06",
  );
  await expect(page.getByRole("row", { name: /DeepSeek Flash/ })).toContainText(
    "0,01",
  );
  await page.getByRole("button", { name: "Пользователи", exact: true }).click();
  await expect(
    page.getByRole("row", { name: /Тестовый пользователь/ }),
  ).toContainText("0,07");
});
