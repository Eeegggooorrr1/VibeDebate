<script setup lang="ts">
import { computed, ref } from "vue";
import { ArrowDownRight, ArrowUpRight } from "@lucide/vue";
import AppButton from "../../components/ui/AppButton.vue";
import LiquidDisclosure from "../../components/ui/LiquidDisclosure.vue";
import { useSkills } from "./useSkills";
import "../../styles/features/skills.css";

const { report, error, loading, load } = useSkills();
const requested = ref(false);
const labels: Record<string, string> = {
  logical_validity: "Логика аргумента",
  evidence_quality: "Работа с доказательствами",
  counterargument_handling: "Ответ на возражения",
};
const stateLabels = {
  strong: "Сильная сторона",
  practice: "Есть что потренировать",
  insufficient: "Мало данных",
};
const order = { strong: 0, practice: 1, insufficient: 2 };
const topics = computed(() =>
  [...(report.value?.categories ?? [])].sort(
    (a, b) =>
      order[a.state] - order[b.state] ||
      Number(b.interested) - Number(a.interested) ||
      b.answers - a.answers ||
      a.name.localeCompare(b.name, "ru"),
  ),
);
const strongCount = computed(
  () => topics.value.filter((item) => item.state === "strong").length,
);
function attempts(count: number) {
  return `По ${count} ${count === 1 ? "дебату" : "дебатам"}`;
}

function loadOnFirstOpen(expanded: boolean) {
  if (!expanded || requested.value) return;
  requested.value = true;
  void load();
}
</script>

<template>
  <LiquidDisclosure
    title="Навыки"
    class="skills-disclosure"
    @update:model-value="loadOnFirstOpen"
  >
    <section v-if="requested" class="skills-panel" aria-label="Навыки">
      <p v-if="report?.period_days" class="muted">
        За {{ report.period_days }} дней
      </p>
      <p v-if="loading" class="muted" role="status">Загружаем результаты…</p>
      <div v-else-if="error" class="skills-error">
        <p role="alert" class="error-message">{{ error }}</p>
        <AppButton variant="quiet" @click="load">Повторить</AppButton>
      </div>
      <template v-else-if="report">
        <ul v-if="report.dimensions?.length" class="skill-meters">
          <li v-for="skill in report.dimensions" :key="skill.key">
            <div class="skill-meter-heading">
              <span>{{ labels[skill.key] ?? skill.key }}</span>
              <strong v-if="skill.score !== null">{{ skill.score }}%</strong>
              <span v-else class="muted">Мало данных</span>
            </div>
            <meter
              v-if="skill.score !== null"
              :aria-label="labels[skill.key] ?? skill.key"
              :value="skill.score"
              min="0"
              max="100"
            />
            <p
              v-if="skill.change"
              class="skill-trend"
              :class="{ 'skill-trend--down': skill.change < 0 }"
            >
              <ArrowUpRight
                v-if="skill.change > 0"
                :size="15"
                aria-hidden="true"
              />
              <ArrowDownRight v-else :size="15" aria-hidden="true" />
              {{ skill.change > 0 ? "+" : "" }}{{ skill.change }} п.п. к
              предыдущему периоду
            </p>
          </li>
        </ul>
        <LiquidDisclosure
          v-if="topics.length"
          title="Карта тем"
          long-content
          :summary="strongCount ? `Сильных · ${strongCount}` : undefined"
        >
          <ul class="skill-topics">
            <li v-for="topic in topics" :key="topic.category_id">
              <div>
                <h3>{{ topic.name }}</h3>
                <p class="muted">
                  <span :class="`skill-state--${topic.state}`">{{
                    stateLabels[topic.state]
                  }}</span
                  ><span v-if="topic.interested"> · В интересах</span>
                </p>
                <p v-if="topic.debates" class="muted">
                  {{ attempts(topic.debates) }}
                </p>
              </div>
              <RouterLink
                v-if="topic.can_train"
                :to="{
                  name: 'new-debate',
                  query: { mode: 'auto', category: topic.category_id },
                }"
                class="app-button app-button--quiet"
                :aria-label="`Тренировать: ${topic.name}`"
                >Тренировать</RouterLink
              >
            </li>
          </ul>
        </LiquidDisclosure>
      </template>
    </section>
  </LiquidDisclosure>
</template>
