import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

test("dashboard mode picker opens automatic setup and skills focus the recommendations", async ({
  page,
}) => {
  test.slow();
  const categories: (string | null)[] = [];
  let skillsRequests = 0;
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
          display_name: "Испытатель",
          onboarding_completed: true,
          interests: [],
          goals: [],
          preferred_difficulty: 1,
          level: "beginner",
        },
      });
    if (path.endsWith("/skills")) {
      skillsRequests += 1;
      return route.fulfill({
        json: {
          period_days: 30,
          dimensions: [
            { key: "logical_validity", score: 75, change: 25, answers: 18 },
            { key: "evidence_quality", score: null, change: null, answers: 0 },
            {
              key: "counterargument_handling",
              score: 62,
              change: -4,
              answers: 16,
            },
          ],
          categories: [
            {
              category_id: "city",
              name: "Город и транспорт",
              state: "practice",
              interested: true,
              answers: 36,
              debates: 2,
              can_train: true,
            },
            ...Array.from({ length: 22 }, (_, index) => ({
              category_id: `topic-${index}`,
              name: `Раздел ${String(index).padStart(2, "0")}`,
              state: "insufficient",
              interested: false,
              answers: 0,
              debates: 0,
              can_train: true,
            })),
          ],
        },
      });
    }
    if (path.endsWith("/usage"))
      return route.fulfill({
        json: {
          plan: "free",
          expires_at: null,
          weekly_percent: 18,
          limit_reached: false,
          resets_at: "2026-11-30T00:00:00Z",
          days: [],
        },
      });
    if (path.endsWith("/basic/suggestions")) {
      categories.push(route.request().postDataJSON().category_id ?? null);
      return route.fulfill({
        json: {
          difficulty: 2,
          options: [
            {
              topic_id: "transport",
              topic_title: "Бесплатный общественный транспорт",
              category: "Город и транспорт",
              user_position: "Город должен сделать проезд бесплатным",
              opponent_position:
                "Плата за проезд помогает поддерживать частоту рейсов",
            },
          ],
        },
      });
    }
    if (path.endsWith("/debates"))
      return route.fulfill({
        json: [
          {
            id: "debate",
            topic_title: "Тема из истории",
            user_position: "За",
            opponent_position: "Против",
            mode: "basic",
            status: "active",
            created_at: "2026-11-24T13:00:00Z",
            chats: [],
          },
        ],
      });
    return route.fulfill({ json: [] });
  });

  mkdirSync(".impeccable/review", { recursive: true });
  await page.goto("/debates");
  await expect(page.getByRole("banner")).not.toHaveClass(/glass-panel/);
  await expect(page.getByRole("navigation")).toHaveClass(/glass-panel/);
  const debateList = page.getByRole("region", { name: "Список дебатов" });
  await expect(debateList).toHaveClass(/glass-panel/);
  const row = debateList.getByRole("article");
  await expect(row).toHaveClass(/glass-panel/);
  await expect(row).toContainText("Тема из истории");
  const addDebate = page.getByRole("link", { name: "Новые дебаты" });
  const headingBox = (await page
    .getByRole("heading", { name: "Мои дебаты" })
    .boundingBox())!;
  const addBox = (await addDebate.boundingBox())!;
  expect(addBox.x - (headingBox.x + headingBox.width)).toBeLessThanOrEqual(12);
  await page.screenshot({
    path: ".impeccable/review/future-dashboard.png",
    animations: "disabled",
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/future-dashboard-mobile.png",
    animations: "disabled",
  });
  await addDebate.click();
  await expect(
    page.getByRole("heading", { name: "Выберите режим" }),
  ).toBeVisible();
  await page.screenshot({
    path: ".impeccable/review/future-chooser-mobile.png",
    animations: "disabled",
  });
  await page.getByRole("link", { name: /^Автоматический/ }).click();
  await expect(
    page.getByRole("article", { name: "Бесплатный общественный транспорт" }),
  ).toBeVisible();
  expect(categories).toEqual([null]);

  await page.getByRole("link", { name: "Профиль" }).click();
  const toggleSkills = page.getByRole("button", {
    name: "Навыки",
    exact: true,
  });
  await expect(toggleSkills).toHaveAttribute("aria-expanded", "false");
  expect(skillsRequests).toBe(0);
  await toggleSkills.press("Enter");
  await expect(toggleSkills).toHaveAttribute("aria-expanded", "true");
  const skills = page.getByRole("region", { name: "Навыки" });
  await expect(skills.getByText("75%")).toBeVisible();
  await expect(skills.getByText(/\+25 п.п./)).toBeVisible();
  await expect(
    skills.locator(".skill-meters").getByText("Мало данных"),
  ).toBeVisible();
  const topicMap = skills.getByRole("button", { name: "Карта тем" });
  const topicRows = skills.locator(".skill-topics");
  await expect(topicRows).toBeHidden();
  await topicMap.click();
  const train = skills.getByRole("link", {
    name: "Тренировать: Город и транспорт",
  });
  await expect(train).toBeVisible();
  const lastTopic = skills.getByRole("link", {
    name: "Тренировать: Раздел 21",
  });
  await topicMap.evaluate(async (button) => {
    const effects = button.closest(".liquid-disclosure")?.getAnimations() ?? [];
    await Promise.all(effects.map((effect) => effect.finished.catch(() => {})));
  });
  await lastTopic.scrollIntoViewIfNeeded();
  await expect(lastTopic).toBeInViewport();
  await topicMap.scrollIntoViewIfNeeded();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/future-profile-mobile.png",
    animations: "disabled",
  });
  await topicMap.evaluate(async (button: HTMLButtonElement) => {
    for (let click = 0; click < 3; click++) {
      button.click();
      await new Promise<void>((resolve) =>
        requestAnimationFrame(() => resolve()),
      );
    }
  });
  await expect(topicMap).toHaveAttribute("aria-expanded", "false");
  await expect(topicRows).toBeHidden();
  await topicMap.press("Enter");
  await expect(train).toBeVisible();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await toggleSkills.click();
  await expect(skills).toBeHidden();
  await toggleSkills.click();
  await expect(train).toBeVisible();
  expect(skillsRequests).toBe(1);
  await train.click();
  await expect(page).toHaveURL(/\/debates\/new\?mode=auto&category=city$/);
  await expect(
    page.getByRole("article", { name: "Бесплатный общественный транспорт" }),
  ).toBeVisible();
  expect(categories).toEqual([null, "city"]);
});

test("automatic options can be rerolled, edited and confirmed without a questionnaire", async ({
  page,
}) => {
  const requests: string[][] = [];
  let confirmed: unknown;
  const draft = (
    id: string,
    topic: string,
    category: string,
    pro: string,
    con: string,
  ) => ({
    topic_id: id,
    topic_title: topic,
    category,
    user_position: pro,
    opponent_position: con,
  });
  const cards = [
    draft(
      "transport",
      "Нужен ли бесплатный общественный транспорт?",
      "Город и транспорт",
      "Бесплатный проезд сделает город доступнее для жителей.",
      "Выручка от билетов помогает поддерживать частоту рейсов.",
    ),
    draft(
      "museum",
      "Должен ли вход в музей быть бесплатным?",
      "Культура и искусство",
      "Вход в постоянные экспозиции должен быть бесплатным.",
      "Умеренная плата за билеты позволяет музеям сохранять коллекции.",
    ),
    draft(
      "homework",
      "Нужно ли задавать домашние задания на выходные?",
      "Образование",
      "Выходные следует оставить для отдыха и семейных занятий.",
      "Короткие задания помогают закрепить материал прошлой недели.",
    ),
  ];
  const otherCards = [
    draft(
      "judges",
      "Стоит ли расширять участие присяжных?",
      "Право и суд",
      "Больше дел следует передавать на рассмотрение присяжных.",
      "Сложные дела требуют опыта профессионального судьи.",
    ),
    draft(
      "cash",
      "Должны ли магазины принимать наличные?",
      "Экономика",
      "Каждый магазин должен принимать наличные.",
      "Выбор способов оплаты следует оставить магазину.",
    ),
    draft(
      "sport",
      "Нужен ли потолок расходов для спортивных клубов?",
      "Спорт и соревнования",
      "Лимит расходов помогает сохранять конкурентный чемпионат.",
      "Клубы должны свободно вкладывать собственные средства.",
    ),
  ];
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
          display_name: "Испытатель",
          onboarding_completed: false,
          interests: [],
          goals: [],
          preferred_difficulty: null,
          level: null,
        },
      });
    if (path.endsWith("/basic/suggestions")) {
      requests.push(route.request().postDataJSON().excluded_topic_ids);
      return route.fulfill({
        json: {
          difficulty: 1,
          options: requests.length === 1 ? cards : otherCards,
        },
      });
    }
    if (path.endsWith("/basic")) {
      const input = route.request().postDataJSON();
      if (input.opponent_position === "Синие носки")
        return route.fulfill({
          status: 422,
          json: { error: { code: "debate_setup_opponent_position" } },
        });
      confirmed = input;
      return route.fulfill({ status: 201, json: { id: "auto-debate" } });
    }
    if (path.endsWith("/debates/auto-debate"))
      return route.fulfill({
        json: {
          ...(confirmed as object),
          id: "auto-debate",
          mode: "basic",
          status: "active",
          chats: [],
        },
      });
    return route.fulfill({ json: [] });
  });

  await page.goto("/onboarding");
  await page.getByRole("link", { name: "Начать без анкеты" }).click();
  await expect(page).toHaveURL(/debates\/new\?mode=auto$/);
  await expect(page.getByRole("article")).toHaveCount(3);
  await expect(page.getByText(/Базовый оппонент.*Начальная/)).toBeVisible();
  mkdirSync(".impeccable/review", { recursive: true });
  await page.screenshot({
    path: ".impeccable/review/automatic-debates-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Другие темы" }).click();
  const card = page.getByRole("article", { name: otherCards[0]!.topic_title });
  await expect(card).toBeVisible();
  expect(requests).toEqual([[], cards.map(({ topic_id }) => topic_id)]);
  expect(confirmed).toBeUndefined();
  await card.getByRole("button", { name: "Изменить" }).click();
  const title = card.getByLabel("Формулировка темы");
  await expect(title).toBeFocused();
  await title.fill("Присяжные в гражданских спорах");
  const edited = page.getByRole("article", {
    name: "Присяжные в гражданских спорах",
  });
  await edited
    .getByLabel("Ваша позиция")
    .fill("Сторонам стоит дать выбор суда присяжных.");
  const opponent = edited.getByLabel("Позиция оппонента");
  await opponent.fill("Синие носки");
  await edited.getByRole("button", { name: "Начать", exact: true }).click();
  const refusal = page.getByRole("dialog", { name: "Дебаты не созданы" });
  await expect(refusal.getByRole("alert")).toHaveText(
    "Укажите позицию оппонента по этой теме.",
  );
  await refusal.getByRole("button", { name: "Понятно" }).click();
  await expect(refusal).toBeHidden();
  await expect(opponent).toHaveValue("Синие носки");
  await opponent.fill("Гражданские споры должен рассматривать профессиональный судья.");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/automatic-debates-mobile.png",
    fullPage: true,
  });
  await edited.getByRole("button", { name: "Начать", exact: true }).click();
  await expect(page).toHaveURL(/\/debates\/auto-debate$/);
  expect(confirmed).toEqual({
    topic_id: "judges",
    topic_title: "Присяжные в гражданских спорах",
    user_position: "Сторонам стоит дать выбор суда присяжных.",
    opponent_position:
      "Гражданские споры должен рассматривать профессиональный судья.",
  });
});
