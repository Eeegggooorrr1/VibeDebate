import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
import type { DebateGame, GameMove, GameTactic } from "../src/api/debate-games";

test("play four rounds, resume, read previous rounds and rematch on mobile", async ({
  page,
}) => {
  test.slow();
  const topic = {
    id: "transport",
    title: "Нужен ли бесплатный общественный транспорт?",
    category: "Город и транспорт",
    positions: [
      "Проезд должен стать бесплатным",
      "Проезд должен оставаться платным",
    ],
  };
  const state: DebateGame = {
    id: "game-1",
    topic_title: topic.title,
    player_position: topic.positions[0]!,
    opponent_position: topic.positions[1]!,
    move_limit: 1200,
    version: 0,
    updated_at: "2026-11-01",
    completed: false,
    difficulty: 2,
    rematch_of: null,
    phase: "player_argument",
    round_number: 1,
    rounds: [],
    verdict: null,
    player_cards: (
      [
        "consequence",
        "counterexample",
        "alternative",
        "principle",
      ] as GameTactic[]
    ).map((tactic, index) => ({
      number: index + 1,
      tactic,
      title: [
        "Доступность",
        "Оплата поездок",
        "Ночной маршрут",
        "Общая польза",
      ][index]!,
      hint: "Объясните, что изменится для горожан.",
    })),
  };
  let rejected = false;
  let created = false;
  const ownThesis = "У каждого района должен быть ночной автобус";
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/src/auth/session.ts*", (route) =>
    route.fulfill({
      contentType: "application/javascript",
      body: `import {ref} from '/node_modules/.vite/deps/vue.js'; const authenticated=ref(true); export const initializeSession=async()=>{}; export const accessToken=async()=> 'test'; export const endSession=()=>{}; export const useSession=()=>({authenticated,logout:async()=>{}});`,
    }),
  );
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/me"))
      return route.fulfill({
        json: {
          id: "u",
          display_name: "Тест",
          onboarding_completed: true,
          interests: [],
          goals: [],
          level: "beginner",
        },
      });
    if (path.endsWith("/usage"))
      return route.fulfill({
        json: {
          plan: "pro",
          weekly_percent: 10,
          resets_at: "2026-11-30T00:00:00Z",
          limit_reached: false,
          days: [],
        },
      });
    if (path.endsWith("/games/topics")) return route.fulfill({ json: [topic] });
    if (path.endsWith("/games")) {
      if (route.request().method() === "GET")
        return route.fulfill({ json: created ? [state] : [] });
      const selection = route.request().postDataJSON();
      if (selection.custom_topic) {
        expect(selection).toMatchObject({
          custom_topic: ownThesis,
          position: 1,
        });
        return route.fulfill({ status: 201, json: { id: "game-2" } });
      }
      expect(selection).toMatchObject({
        topic_id: topic.id,
        position: 0,
      });
      created = true;
      return route.fulfill({ status: 201, json: state });
    }
    if (path.endsWith("/move")) {
      const move = route.request().postDataJSON() as GameMove;
      if (state.phase === "player_argument") {
        const card = state.player_cards.find(
          (item) => item.number === move.card_number,
        )!;
        state.rounds.push({
          number: state.round_number,
          initiator: "player",
          card_number: card.number,
          card_title: card.title,
          tactic: card.tactic,
          argument: move.content,
          rebuttal: null,
        });
        state.phase = "opponent_rebuttal";
      } else {
        state.rounds.at(-1)!.rebuttal = move.content;
        if (state.round_number === 4) state.phase = "judging";
        else {
          state.round_number++;
          state.phase = "player_argument";
        }
      }
      state.version++;
      return route.fulfill({ json: state });
    }
    if (path.endsWith("/advance")) {
      if (!rejected) {
        rejected = true;
        return route.fulfill({
          status: 503,
          json: { error: { code: "ai_unavailable" } },
        });
      }
      expect(route.request().postDataJSON()).toEqual({
        version: state.version,
      });
      if (state.phase === "opponent_rebuttal") {
        state.rounds.at(-1)!.rebuttal =
          "Меньше билетов — меньше денег на вечерние рейсы.";
        state.round_number++;
        state.phase = "opponent_argument";
      } else if (state.phase === "opponent_argument") {
        state.rounds.push({
          number: state.round_number,
          initiator: "opponent",
          card_number: 1,
          card_title: "Частота рейсов",
          tactic: "consequence",
          argument: "Выручка от билетов помогает сохранять частоту рейсов.",
          rebuttal: null,
        });
        state.phase = "player_rebuttal";
      } else {
        state.phase = "completed";
        state.completed = true;
        state.verdict = {
          winner: "player",
          deciding_round: 3,
          reason: "Вы разделили цену поездки и финансирование маршрутов.",
          alternative: "Сравнить стоимость двух систем на одном маршруте.",
        };
      }
      state.version++;
      return route.fulfill({ json: state });
    }
    if (path.endsWith("/rematch"))
      return route.fulfill({ status: 201, json: { id: "game-2" } });
    if (path.endsWith("/game-2"))
      return route.fulfill({
        json: {
          ...state,
          id: "game-2",
          rounds: [],
          round_number: 1,
          version: 0,
          phase: "player_argument",
          completed: false,
          player_position: state.opponent_position,
          opponent_position: state.player_position,
          verdict: null,
          rematch_of: "game-1",
        },
      });
    if (path.endsWith("/game-1")) return route.fulfill({ json: state });
    return route.fulfill({ json: [] });
  });

  mkdirSync(".impeccable/review", { recursive: true });
  await page.goto("/debates/new");
  await page.getByRole("link", { name: /^Игровой/ }).click();
  await page
    .getByRole("button", { name: new RegExp(topic.title.slice(0, -1)) })
    .click();
  await page.getByRole("radio", { name: topic.positions[0] }).check();
  await page.getByRole("button", { name: "Начать партию" }).click();
  await expect(page).toHaveURL(/games\/game-1$/);
  await expect(page.getByRole("heading", { name: "Раунд 1" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Карты игрока" }).getByRole("button"),
  ).toHaveCount(4);
  await page.screenshot({
    path: ".impeccable/review/game-mobile.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: /Доступность/ }).click();
  await page
    .getByLabel("Ваш аргумент")
    .fill("Дешевле добраться до работы, особенно с пересадками.");
  await page.getByRole("button", { name: "Разыграть карту" }).click();
  await expect(
    page.getByRole("button", { name: "Продолжить партию" }),
  ).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Раунд 1" })).toBeVisible();
  await expect(
    page.getByText("Меньше билетов", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Доступность/ }),
  ).toHaveAttribute("data-played", "true");
  await page.screenshot({
    path: ".impeccable/review/game-round-review.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Следующий раунд" }).click();
  await expect(page.getByRole("heading", { name: "Раунд 2" })).toBeVisible();
  await page
    .getByLabel("Ваше возражение")
    .fill("Город уже оплачивает половину рейсов из бюджета.");
  await page.getByRole("button", { name: "Ответить", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Раунд 2" })).toBeVisible();
  await page.getByRole("button", { name: "Следующий раунд" }).click();
  await expect(page.getByRole("heading", { name: "Раунд 3" })).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Доступность/ }),
  ).toBeDisabled();
  await page.getByRole("button", { name: /Сыгранные раунды/ }).click();
  await page.getByRole("button", { name: /^Раунд 1/ }).click();
  await expect(
    page.getByText("Меньше билетов", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Ночной маршрут/ }).click();
  await page
    .getByLabel("Ваш аргумент")
    .fill("Частоту рейсов можно закрепить отдельно в контракте.");
  await page.getByRole("button", { name: "Разыграть карту" }).click();
  await expect(page.getByRole("heading", { name: "Раунд 3" })).toBeVisible();
  await page.getByRole("button", { name: "Следующий раунд" }).click();
  await expect(page.getByRole("heading", { name: "Раунд 4" })).toBeVisible();
  await page
    .getByLabel("Ваше возражение")
    .fill("Если расходы не меняются, вопрос только в источнике денег.");
  await page.getByRole("button", { name: "Ответить", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Раунд 4" })).toBeVisible();
  await page.getByRole("button", { name: "Получить вердикт" }).click();
  await expect(
    page.getByRole("heading", { name: "Вы выиграли" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Решающий раунд|Ключевой раунд/ }),
  ).toHaveCount(0);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.screenshot({
    path: ".impeccable/review/game-verdict.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: /Реванш за другую сторону/ }).click();
  await expect(page).toHaveURL(/games\/game-2$/);
  await expect(page.getByRole("heading", { name: "Раунд 1" })).toBeVisible();
  await page.goto("/debates");
  const played = page.getByRole("region", { name: "Игровые партии" });
  await expect(played.getByRole("link", { name: /Вердикт/ })).toHaveAttribute(
    "href",
    "/games/game-1",
  );
  await page.goto("/games");
  await page.getByRole("button", { name: "Своя тема" }).click();
  await page.getByLabel("Тезис").fill(ownThesis);
  await page.getByRole("radio", { name: "Против тезиса" }).check();
  await page.screenshot({
    path: ".impeccable/review/game-custom-topic.png",
    fullPage: true,
    animations: "disabled",
  });
  await page.getByRole("button", { name: "Начать партию" }).click();
  await expect(page).toHaveURL(/games\/game-2$/);
});
