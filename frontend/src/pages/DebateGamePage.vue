<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { ArrowRight, Check, Flag, RotateCcw, Swords } from "@lucide/vue";
import { useRoute, useRouter } from "vue-router";
import AppButton from "../components/ui/AppButton.vue";
import GlassPanel from "../components/ui/GlassPanel.vue";
import LiquidDisclosure from "../components/ui/LiquidDisclosure.vue";
import GameHand from "../features/games/GameHand.vue";
import GameRoundView from "../features/games/GameRoundView.vue";
import { useDebateGame } from "../features/games/useDebateGame";
import {
  gameFailure,
  rematchGame,
  type GameVerdict,
} from "../api/debate-games";
import "../styles/features/games.css";

const route = useRoute();
const router = useRouter();
const id = () => String(route.params.id);
const {
  game,
  error,
  loading,
  playing,
  thinking,
  automatic,
  reviewRound,
  load,
  submit,
  continueGame,
  nextRound,
} = useDebateGame(id);
const content = ref("");
const selected = ref<number | null>(null);
const rematching = ref(false);
const rematchError = ref("");
let rematchKey: string | undefined;

const displayedRound = computed(
  () => reviewRound.value?.number ?? game.value?.round_number,
);
const active = computed(() =>
  game.value?.rounds.find((round) => round.number === displayedRound.value),
);
const history = computed(
  () =>
    game.value?.rounds.filter(
      (round) => game.value?.completed || round.number !== displayedRound.value,
    ) ?? [],
);
const used = computed(
  () =>
    game.value?.rounds
      .filter((round) => round.initiator === "player")
      .map((round) => round.card_number) ?? [],
);
const opening = computed(
  () => !reviewRound.value && game.value?.phase === "player_argument",
);
const playerTurn = computed(
  () =>
    !reviewRound.value &&
    (opening.value || game.value?.phase === "player_rebuttal"),
);
const chosen = computed(() =>
  game.value?.player_cards.find((card) => card.number === selected.value),
);
const results: Record<GameVerdict["winner"], string> = {
  player: "Вы выиграли",
  opponent: "Оппонент выиграл",
  draw: "Ничья",
};

watch(id, () => {
  content.value = "";
  selected.value = null;
  rematchKey = undefined;
  rematchError.value = "";
});

async function play() {
  if (
    !game.value ||
    !playerTurn.value ||
    !content.value.trim() ||
    (opening.value && selected.value === null)
  )
    return;
  if (
    await submit({
      round_number: game.value.round_number,
      content: content.value.trim(),
      card_number: selected.value,
    })
  ) {
    content.value = "";
    selected.value = null;
  }
}

async function rematch() {
  if (rematching.value || !game.value?.completed) return;
  rematching.value = true;
  rematchError.value = "";
  try {
    const game = await rematchGame(id(), (rematchKey ??= crypto.randomUUID()));
    await router.push({ name: "game", params: { id: game.id } });
  } catch (reason) {
    rematchError.value = gameFailure(reason);
  } finally {
    rematching.value = false;
  }
}
</script>

<template>
  <main class="debate-page game-page">
    <RouterLink class="muted" :to="{ name: 'game-lobby' }"
      >К партиям</RouterLink
    >
    <p v-if="loading" class="muted game-state" role="status">
      Открываем партию…
    </p>
    <div v-else-if="!game && error" class="game-state">
      <p class="error-message" role="alert">{{ error }}</p>
      <AppButton variant="secondary" @click="load">Повторить</AppButton>
    </div>

    <template v-if="game">
      <header class="game-match-heading">
        <div>
          <h1>{{ game.topic_title }}</h1>
          <p class="game-player-position">
            <strong>Вы</strong> · {{ game.player_position }}
          </p>
          <p class="game-player-position">
            <strong>Оппонент</strong> · {{ game.opponent_position }}
          </p>
        </div>
        <ol class="game-progress" aria-label="Раунды партии">
          <li
            v-for="number in 4"
            :key="number"
            :aria-current="
              !game.completed && displayedRound === number ? 'step' : undefined
            "
            :class="{
              'is-past':
                game.completed || (displayedRound && number < displayedRound),
            }"
          >
            <span class="sr-only">Раунд {{ number }}</span>
            <Check
              v-if="
                game.completed || (displayedRound && number < displayedRound)
              "
              :size="16"
              aria-hidden="true"
            />
            <span v-else aria-hidden="true">{{ number }}</span>
          </li>
        </ol>
      </header>

      <GlassPanel
        v-if="game.verdict"
        class="game-verdict"
        :data-winner="game.verdict.winner"
      >
        <div class="game-verdict-heading">
          <Flag :size="29" aria-hidden="true" />
          <h2>{{ results[game.verdict.winner] }}</h2>
        </div>
        <div class="game-verdict-details">
          <div class="game-verdict-reason">
            <h3>Что решило партию</h3>
            <p>{{ game.verdict.reason }}</p>
          </div>
          <div class="game-verdict-reason">
            <h3>Другой ход</h3>
            <p>{{ game.verdict.alternative }}</p>
          </div>
        </div>
        <p v-if="rematchError" role="alert" class="error-message">
          {{ rematchError }}
        </p>
        <div class="game-verdict-actions">
          <AppButton :busy="rematching" @click="rematch"
            ><RotateCcw :size="17" aria-hidden="true" />Реванш за другую
            сторону</AppButton
          >
          <RouterLink
            v-if="game.rematch_of"
            :to="{ name: 'game', params: { id: game.rematch_of } }"
            class="app-button app-button--quiet"
            >Прошлый вердикт</RouterLink
          >
        </div>
      </GlassPanel>

      <div
        class="game-table"
        :class="{
          'game-table--done': game.completed,
          'game-table--rebuttal': game.phase === 'player_rebuttal',
        }"
      >
        <section
          v-if="!game.completed"
          class="game-stage"
          aria-label="Ход партии"
        >
          <GlassPanel class="game-stage-panel">
            <header class="game-round-heading">
              <h2>Раунд {{ displayedRound }}</h2>
              <span v-if="reviewRound">Раунд завершён</span>
              <span v-else>{{
                displayedRound && displayedRound % 2
                  ? "Ваша инициатива"
                  : "Инициатива оппонента"
              }}</span>
            </header>
            <GameRoundView v-if="active" :round="active" />
            <p v-else-if="opening" class="game-state">
              <Swords :size="19" aria-hidden="true" />{{
                chosen
                  ? chosen.title
                  : "Выберите карту, с которой начнёте раунд."
              }}
            </p>
            <p v-if="thinking" class="game-state" role="status">
              {{
                game.phase === "judging"
                  ? "Судья подводит итог…"
                  : "Оппонент готовит ход…"
              }}
            </p>
            <p v-if="error" class="error-message" role="alert">{{ error }}</p>
            <AppButton
              v-if="reviewRound"
              class="game-next-round"
              :busy="thinking"
              @click="nextRound"
            >
              {{
                game.phase === "judging"
                  ? "Получить вердикт"
                  : "Следующий раунд"
              }}
              <ArrowRight :size="17" aria-hidden="true" />
            </AppButton>
            <AppButton
              v-else-if="error && automatic && !thinking"
              variant="secondary"
              @click="continueGame"
              >Продолжить партию</AppButton
            >
          </GlassPanel>
        </section>

        <div class="game-side-rail">
          <GameHand
            v-if="!game.completed"
            :cards="game.player_cards"
            :used="used"
            :selected="selected"
            :enabled="opening && !playing"
            @select="selected = $event"
          />
          <LiquidDisclosure
            v-if="history.length"
            class="game-round-history"
            title="Сыгранные раунды"
            :summary="String(history.length)"
          >
            <div class="game-archive">
              <LiquidDisclosure
                v-for="round in history"
                :key="round.number"
                :title="`Раунд ${round.number}`"
                :summary="round.card_title"
              >
                <GameRoundView :round="round" />
              </LiquidDisclosure>
            </div>
          </LiquidDisclosure>
        </div>

        <GlassPanel v-if="playerTurn" class="game-composer" inset>
          <form @submit.prevent="play">
            <label for="game-reply">{{
              opening ? "Ваш аргумент" : "Ваше возражение"
            }}</label>
            <textarea
              id="game-reply"
              v-model="content"
              rows="3"
              class="text-input"
              :maxlength="game.move_limit"
              :disabled="playing"
              required
            ></textarea>
            <AppButton
              type="submit"
              :busy="playing"
              :disabled="!content.trim() || (opening && selected === null)"
            >
              {{ opening ? "Разыграть карту" : "Ответить" }}
              <ArrowRight :size="17" aria-hidden="true" />
            </AppButton>
            <AppButton
              v-if="error"
              variant="quiet"
              :disabled="playing"
              @click="load"
              >Обновить партию</AppButton
            >
          </form>
        </GlassPanel>
      </div>
    </template>
  </main>
</template>
