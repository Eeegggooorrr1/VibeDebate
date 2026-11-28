<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { ArrowRight, Swords } from "@lucide/vue";
import { useRouter } from "vue-router";
import DifficultySlider from "../components/debates/DifficultySlider.vue";
import GameHistory from "../features/games/GameHistory.vue";
import AppButton from "../components/ui/AppButton.vue";
import GlassPanel from "../components/ui/GlassPanel.vue";
import {
  createGame,
  gameFailure,
  gameTopics,
  type GameTopic,
} from "../api/debate-games";
import "../styles/features/games.css";

const router = useRouter();
const topics = ref<GameTopic[]>([]);
const custom = ref(false);
const customTopic = ref("");
const category = ref("");
const topicId = ref("");
const position = ref<0 | 1>();
const difficulty = ref(1);
const loading = ref(false);
const starting = ref(false);
const error = ref("");
const topicError = ref("");
const topic = computed(() =>
  topics.value.find((item) => item.id === topicId.value),
);
const categories = computed(() => [
  ...new Set(topics.value.map((item) => item.category)),
]);
const visibleTopics = computed(() =>
  topics.value.filter(
    (item) => !category.value || item.category === category.value,
  ),
);
const customSides = ["За тезис", "Против тезиса"];
const positions = computed(() =>
  custom.value
    ? customTopic.value.trim()
      ? customSides
      : undefined
    : topic.value?.positions,
);
let requestId: string | undefined;

watch(category, (name) => {
  if (name && topic.value?.category !== name) topicId.value = "";
});
watch([topicId, custom], () => {
  position.value = undefined;
});
watch([topicId, custom, customTopic, position, difficulty], () => {
  requestId = undefined;
});

async function loadTopics() {
  topicError.value = "";
  loading.value = true;
  try {
    topics.value = await gameTopics();
  } catch (reason) {
    topicError.value = gameFailure(reason);
  } finally {
    loading.value = false;
  }
}

async function start() {
  if (starting.value || !positions.value || position.value === undefined)
    return;
  starting.value = true;
  error.value = "";
  try {
    const result = await createGame({
      ...(custom.value
        ? { custom_topic: customTopic.value.trim() }
        : { topic_id: topicId.value }),
      position: position.value,
      difficulty: difficulty.value,
      request_id: (requestId ??= crypto.randomUUID()),
    });
    await router.push({ name: "game", params: { id: result.id } });
  } catch (reason) {
    error.value = gameFailure(reason);
  } finally {
    starting.value = false;
  }
}

onMounted(loadTopics);
</script>

<template>
  <main class="debate-page game-lobby">
    <RouterLink class="muted" to="/debates/new">К выбору режима</RouterLink>
    <header class="game-lobby-heading">
      <Swords :size="32" aria-hidden="true" />
      <div>
        <h1>Игровые дебаты</h1>
        <p class="muted">Четыре раунда, по две карты на сторону.</p>
      </div>
    </header>

    <GlassPanel class="game-setup">
      <form class="debate-form game-setup-form" @submit.prevent="start">
        <fieldset class="game-topic-picker" :disabled="starting">
          <legend class="sr-only">Тема</legend>
          <div class="mode-switch">
            <button
              type="button"
              :aria-pressed="!custom"
              @click="custom = false"
            >
              Из каталога
            </button>
            <button type="button" :aria-pressed="custom" @click="custom = true">
              Своя тема
            </button>
          </div>
          <label v-if="custom">
            Тезис
            <textarea
              v-model="customTopic"
              class="text-input"
              rows="3"
              maxlength="2000"
              required
            />
          </label>
          <template v-else>
            <p v-if="loading" class="muted" role="status">Загружаем темы…</p>
            <p v-else-if="topicError" class="error-message" role="alert">
              {{ topicError }}
              <button type="button" @click="loadTopics">Повторить</button>
            </p>
            <p v-else-if="!topics.length" class="muted">
              В каталоге пока нет тем для игры.
            </p>
            <template v-else>
              <div
                v-if="categories.length > 1"
                class="mode-switch game-category-filters"
                role="group"
                aria-label="Категории"
              >
                <button
                  type="button"
                  :aria-pressed="!category"
                  @click="category = ''"
                >
                  Все категории
                </button>
                <button
                  v-for="name in categories"
                  :key="name"
                  type="button"
                  :aria-pressed="category === name"
                  @click="category = name"
                >
                  {{ name }}
                </button>
              </div>
              <div
                class="wizard-choices topic-choices game-topic-choices"
                role="group"
                aria-label="Темы каталога"
              >
                <button
                  v-for="item in visibleTopics"
                  :key="item.id"
                  type="button"
                  class="layer-choice"
                  :aria-pressed="topicId === item.id"
                  @click="topicId = item.id"
                >
                  <strong>{{ item.title }}</strong>
                  <span v-if="!category">{{ item.category }}</span>
                </button>
              </div>
            </template>
          </template>
        </fieldset>
        <div class="game-setup-options">
          <fieldset
            v-if="positions"
            class="game-side-options"
            :disabled="starting"
          >
            <legend>Ваша позиция</legend>
            <label
              v-for="(side, index) in positions"
              :key="side"
              class="game-side-choice"
            >
              <input
                v-model="position"
                type="radio"
                name="game-side"
                :value="index"
              />
              <span>{{ side }}</span>
            </label>
          </fieldset>
          <DifficultySlider
            v-model="difficulty"
            :levels="[1, 2, 3]"
            :disabled="starting"
          />
          <p v-if="error" class="error-message" role="alert">{{ error }}</p>
          <AppButton
            type="submit"
            :disabled="!positions || position === undefined"
            :busy="starting"
          >
            {{ starting ? "Раздаём карты…" : "Начать партию" }}
            <ArrowRight :size="16" aria-hidden="true" />
          </AppButton>
        </div>
      </form>
    </GlassPanel>

    <GameHistory title="Ваши партии" />
  </main>
</template>
