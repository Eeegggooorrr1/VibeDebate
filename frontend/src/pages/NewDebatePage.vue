<script setup lang="ts">
import DifficultySlider from "../components/debates/DifficultySlider.vue";
import PersonaPicker from "../components/debates/PersonaPicker.vue";
import DebateModePicker from "../components/debates/DebateModePicker.vue";
import { defaultPersonaId, personaImage } from "../features/debates/personas";
import { computed, nextTick, ref, watch } from "vue";
import { ArrowRight, Search } from "@lucide/vue";
import { useRoute, useRouter } from "vue-router";
import GlassPanel from "../components/ui/GlassPanel.vue";
import AppButton from "../components/ui/AppButton.vue";
import { request } from "../api/http";
import { post, failure } from "../api/debates";
import type { Debate, Topic, Persona, Category } from "../api/debate-contracts";
import AutomaticDebatePanel from "../features/debates/AutomaticDebatePanel.vue";
import { useProfile } from "../features/profile/useProfile";
import { useTopicCatalog } from "../features/debates/useTopicCatalog";
const router = useRouter();
const route = useRoute();
const { profile } = useProfile();
const mode = computed(() =>
  route.query.mode === "auto" || route.query.mode === "advanced"
    ? route.query.mode
    : undefined,
);
const focusCategory = computed(() =>
  typeof route.query.category === "string" ? route.query.category : undefined,
);
const catalog = useTopicCatalog();
const {
  category,
  query,
  filtered,
  loading: topicsLoading,
  error: topicError,
} = catalog;
const step = ref(0);
const stepHeading = ref<HTMLElement>();
const topicList = ref<HTMLElement>();
const positionField = ref<HTMLTextAreaElement>();
const customPosition = ref(false);
function go(value: number) {
  if (topicList.value) catalog.rememberOffset(topicList.value);
  step.value = value;
  error.value = "";
}

const categories = ref<Category[]>([]),
  personas = ref<Persona[]>([]);
const selected = ref<Topic>(),
  custom = ref(false),
  customTopic = ref(""),
  positions = ref<Record<string, string>>({}),
  persona = ref(""),
  difficulty = ref(1),
  loading = ref(true),
  busy = ref(false),
  error = ref("");
const topicTitle = computed(() =>
  custom.value ? customTopic.value.trim() : selected.value?.title,
);
const positionKey = computed(() =>
  custom.value ? "custom" : (selected.value?.id ?? ""),
);
const position = computed({
  get: () => positions.value[positionKey.value] ?? "",
  set: (value: string) => {
    positions.value[positionKey.value] = value;
  },
});
const selectedPersona = computed(() =>
  personas.value.find((p) => p.id === persona.value),
);
const summary = computed(() =>
  [
    {
      step: 0,
      label: "Каталог",
      value: custom.value
        ? "Своя тема"
        : (categories.value.find((entry) => entry.id === category.value)
            ?.name ?? "Все темы"),
    },
    { step: 1, label: "Тема", value: topicTitle.value },
    { step: 2, label: "Позиция", value: position.value.trim() },
    { step: 3, label: "Оппонент", value: selectedPersona.value?.name },
  ].filter((entry) => entry.step < step.value && entry.value),
);
const levels = computed(
  () =>
    personas.value.find((p) => p.id === persona.value)
      ?.available_difficulties || [1, 2, 3],
);
watch(levels, (v) => {
  if (!v.includes(difficulty.value)) difficulty.value = v[0] || 1;
});
function chooseCatalog(id?: string) {
  custom.value = id === undefined;
  if (id !== undefined) void catalog.load(id);
  go(1);
}
function chooseTopic(topic: Topic) {
  selected.value = topic;
  openPosition();
}
function openPosition() {
  customPosition.value =
    custom.value ||
    !selected.value?.default_positions.length ||
    (Boolean(position.value) &&
      !selected.value.default_positions.includes(position.value));
  go(2);
}
function choosePosition(value: string) {
  position.value = value;
  go(3);
}
async function showCustomPosition() {
  customPosition.value = true;
  await nextTick();
  positionField.value?.focus();
}
function choosePersona(id: string) {
  persona.value = id;
  go(4);
}
function afterStep() {
  stepHeading.value?.focus({ preventScroll: true });
  catalog.restoreOffset(topicList.value);
}
function searchTopics() {
  if (!topicList.value) return;
  topicList.value.scrollTop = 0;
  catalog.rememberOffset(topicList.value);
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    [categories.value, personas.value] = await Promise.all([
      request<Category[]>("/topics/categories"),
      request<Persona[]>("/topics/opponents"),
    ]);
    persona.value = defaultPersonaId(personas.value);
  } catch (e) {
    error.value = failure(e);
  } finally {
    loading.value = false;
  }
}
watch(
  mode,
  (selectedMode) => {
    if (selectedMode === "advanced" && !personas.value.length) void load();
  },
  { immediate: true },
);
async function create() {
  if (
    step.value !== 4 ||
    busy.value ||
    !topicTitle.value ||
    !position.value.trim()
  )
    return;
  busy.value = true;
  error.value = "";
  try {
    const debate = await post<Debate>("/debates/advanced", {
      ...(custom.value
        ? { custom_topic: customTopic.value.trim() }
        : { topic_id: selected.value?.id }),
      user_position: position.value.trim(),
      ...(persona.value ? { opponent_persona_id: persona.value } : {}),
      difficulty: difficulty.value,
    });
    await router.push(`/debates/${debate.id}`);
  } catch (e) {
    error.value = failure(e);
  } finally {
    busy.value = false;
  }
}
function submit() {
  if (step.value === 1 && custom.value && topicTitle.value) openPosition();
  else if (step.value === 2 && customPosition.value && position.value.trim())
    go(3);
  else if (step.value === 4) void create();
}
</script>
<template>
  <main class="debate-page create-page">
    <RouterLink
      v-if="mode && profile?.onboardingCompleted"
      to="/debates/new"
      class="muted"
      >К выбору режима</RouterLink
    >
    <RouterLink
      v-else-if="profile?.onboardingCompleted"
      to="/debates"
      class="muted"
      >К моим дебатам</RouterLink
    >
    <RouterLink v-else to="/onboarding" class="muted">К анкете</RouterLink>
    <header class="debate-heading">
      <h1>Новые дебаты</h1>
    </header>
    <DebateModePicker v-if="!mode" />
    <AutomaticDebatePanel
      v-else-if="mode === 'auto'"
      :key="focusCategory"
      :category="focusCategory"
    />
    <GlassPanel v-else class="create-panel wizard-panel">
      <nav
        v-if="summary.length"
        class="wizard-summary"
        aria-label="Выбранные настройки"
      >
        <button
          v-for="entry in summary"
          :key="entry.step"
          type="button"
          :disabled="busy"
          :aria-label="'Изменить: ' + entry.label + ' — ' + entry.value"
          :title="entry.value"
          @click="go(entry.step)"
        >
          <span>{{ entry.label }}</span>
          <strong>{{ entry.value }}</strong>
        </button>
      </nav>
      <p v-if="loading" role="status" class="empty-state">Загружаем каталог…</p>
      <div v-else-if="!personas.length" class="wizard-step">
        <p v-if="error" role="alert" class="error-message">{{ error }}</p>
        <AppButton variant="secondary" @click="load"
          >Обновить каталог</AppButton
        >
      </div>
      <form v-else class="debate-form" @submit.prevent="submit">
        <Transition name="step" mode="out-in" @after-enter="afterStep">
          <section :key="step" class="wizard-step">
            <h2 ref="stepHeading" tabindex="-1">
              {{
                [
                  "Что вам интересно?",
                  custom ? "О чём будем спорить?" : "Выберите тему",
                  "Какую позицию вы займёте?",
                  "Кто будет вашим оппонентом?",
                  "Насколько сложным будет спор?",
                ][step]
              }}
            </h2>
            <fieldset :disabled="busy">
              <legend class="sr-only">Настройки дебатов</legend>
              <div v-if="step === 0" class="wizard-choices">
                <button
                  type="button"
                  class="layer-choice wizard-action"
                  @click="chooseCatalog()"
                >
                  <strong>Своя тема</strong
                  ><ArrowRight :size="17" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  class="layer-choice wizard-action"
                  @click="chooseCatalog('')"
                >
                  <strong>Все темы</strong
                  ><ArrowRight :size="17" aria-hidden="true" />
                </button>
                <button
                  v-for="entry in categories"
                  :key="entry.id"
                  type="button"
                  class="layer-choice wizard-action"
                  @click="chooseCatalog(entry.id)"
                >
                  <strong>{{ entry.name }}</strong
                  ><ArrowRight :size="17" aria-hidden="true" />
                </button>
              </div>
              <template v-else-if="step === 1">
                <label v-if="custom"
                  >Тема
                  <textarea
                    v-model="customTopic"
                    class="text-input"
                    rows="4"
                    maxlength="2000"
                    required
                  />
                </label>
                <template v-else>
                  <label class="wizard-search">
                    <span class="sr-only">Найти тему</span>
                    <Search :size="18" aria-hidden="true" />
                    <input
                      v-model="query"
                      type="search"
                      class="text-input"
                      placeholder="Найти тему"
                      @input="searchTopics"
                    />
                  </label>
                  <div
                    ref="topicList"
                    class="wizard-choices topic-choices"
                    :class="{ 'topic-choices--filtered': query.trim() }"
                    role="group"
                    aria-label="Темы"
                    :aria-busy="topicsLoading"
                  >
                    <p v-if="topicsLoading" role="status" class="empty-state">
                      Загружаем темы…
                    </p>
                    <p
                      v-else-if="topicError"
                      role="alert"
                      class="error-message"
                    >
                      {{ topicError }}
                      <button type="button" @click="catalog.load()">
                        Повторить
                      </button>
                    </p>
                    <template v-else>
                      <button
                        v-for="topic in filtered"
                        :key="topic.id"
                        type="button"
                        class="layer-choice"
                        @click="chooseTopic(topic)"
                      >
                        <strong>{{ topic.title }}</strong>
                        <span v-if="topic.description">{{
                          topic.description
                        }}</span>
                      </button>
                      <p v-if="!filtered.length" class="empty-state">
                        {{
                          query.trim()
                            ? "По этому запросу ничего не найдено."
                            : "В этой категории пока нет тем."
                        }}
                      </p>
                    </template>
                  </div>
                </template>
              </template>
              <template v-else-if="step === 2">
                <div
                  v-if="!custom && selected?.default_positions.length"
                  class="wizard-choices"
                >
                  <button
                    v-for="entry in selected.default_positions"
                    :key="entry"
                    type="button"
                    class="layer-choice wizard-action"
                    @click="choosePosition(entry)"
                  >
                    <strong>{{ entry }}</strong
                    ><ArrowRight :size="17" aria-hidden="true" />
                  </button>
                  <button
                    v-if="!customPosition"
                    type="button"
                    class="layer-choice wizard-action"
                    @click="showCustomPosition"
                  >
                    <strong>Своя позиция</strong
                    ><ArrowRight :size="17" aria-hidden="true" />
                  </button>
                </div>
                <label v-if="customPosition"
                  >Ваша позиция
                  <textarea
                    ref="positionField"
                    v-model="position"
                    class="text-input"
                    rows="4"
                    maxlength="4000"
                    required
                  />
                </label>
              </template>
              <PersonaPicker
                v-else-if="step === 3"
                :model-value="persona"
                :personas="personas"
                @update:model-value="choosePersona"
              />
              <template v-else>
                <GlassPanel inset class="wizard-context">
                  <h3>{{ topicTitle }}</h3>
                  <p>{{ position }}</p>
                </GlassPanel>
                <p v-if="selectedPersona" class="persona-selection-preview">
                  <img :src="personaImage(selectedPersona)" alt="" />{{
                    selectedPersona.name
                  }}
                </p>
                <DifficultySlider
                  v-model="difficulty"
                  :levels="levels"
                  :persona="selectedPersona"
                  :disabled="busy"
                />
              </template>
            </fieldset>
          </section>
        </Transition>
        <p v-if="error" class="error-message" role="alert">{{ error }}</p>
        <footer v-if="step > 0" class="wizard-actions">
          <AppButton
            type="button"
            variant="quiet"
            :disabled="busy"
            @click="step === 3 ? openPosition() : go(step - 1)"
          >
            Назад
          </AppButton>
          <AppButton
            v-if="step === 1 && custom"
            type="submit"
            :disabled="!topicTitle"
          >
            Выбрать позицию
          </AppButton>
          <AppButton
            v-else-if="step === 2 && customPosition"
            type="submit"
            :disabled="!position.trim()"
          >
            Выбрать оппонента
          </AppButton>
          <AppButton v-else-if="step === 4" type="submit" :busy="busy">
            {{ busy ? "Готовим дебаты…" : "Начать дебаты" }}
          </AppButton>
        </footer>
      </form>
    </GlassPanel>
  </main>
</template>
