import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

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
      confirmed = route.request().postDataJSON();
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
  await card.getByRole("button", { name: "Редактировать" }).click();
  const title = card.getByLabel("Формулировка темы");
  await expect(title).toBeFocused();
  await title.fill("Присяжные в гражданских спорах");
  const edited = page.getByRole("article", {
    name: "Присяжные в гражданских спорах",
  });
  await edited
    .getByLabel("Ваша позиция")
    .fill("Сторонам стоит дать выбор суда присяжных.");
  await edited
    .getByLabel("Позиция оппонента")
    .fill("Гражданские споры должен рассматривать профессиональный судья.");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({
    path: ".impeccable/review/automatic-debates-mobile.png",
    fullPage: true,
  });
  await edited.getByRole("button", { name: "Начать дебаты" }).click();
  await expect(page).toHaveURL(/\/debates\/auto-debate$/);
  expect(confirmed).toEqual({
    topic_id: "judges",
    topic_title: "Присяжные в гражданских спорах",
    user_position: "Сторонам стоит дать выбор суда присяжных.",
    opponent_position:
      "Гражданские споры должен рассматривать профессиональный судья.",
  });
});
