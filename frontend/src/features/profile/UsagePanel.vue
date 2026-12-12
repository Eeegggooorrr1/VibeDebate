<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import AppButton from "../../components/ui/AppButton.vue";
import LiquidDisclosure from "../../components/ui/LiquidDisclosure.vue";
import { useUsage } from "./useUsage";
import { openSubscriptionKey } from "./useSubscriptionOffer";
import "../../styles/features/usage.css";

const { report, period, loading, saving, error, load, cancelDemo } = useUsage();
const openSubscription = inject(openSubscriptionKey);
const selected = ref("");
const date = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
});
const utcDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const percent = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const days = computed(() => report.value?.days ?? []);
const firstDay = computed(() => days.value[0]);
const lastDay = computed(() => days.value.at(-1));
const dayMax = computed(() =>
  Math.max(0.01, ...days.value.map((day) => day.percent)),
);
const selectedDay = computed(() =>
  days.value.find((day) => day.day === selected.value),
);

onMounted(() => {
  if (!loading.value) void load();
});
watch(days, (value) => {
  if (!value.some((day) => day.day === selected.value)) selected.value = "";
});

function dayLabel(day: string) {
  return utcDate.format(new Date(day));
}
</script>

<template>
  <LiquidDisclosure
    title="Подписка и расход"
    :summary="
      report
        ? `${report.plan === 'pro' ? 'Pro' : 'Free'} · ${percent.format(report.weekly_percent)}%`
        : undefined
    "
  >
    <section class="usage-panel" aria-label="Подписка и расход">
      <p v-if="error" class="error-message" role="alert">
        {{ error }}
        <button class="usage-text-button" type="button" @click="load()">
          Повторить
        </button>
      </p>
      <p v-if="loading && !report" class="muted" role="status">
        Загружаем расход…
      </p>
      <template v-if="report">
        <div class="usage-week">
          <div class="usage-week-label">
            <label for="usage-weekly-progress">Недельный лимит</label>
            <strong>{{ percent.format(report.weekly_percent) }}%</strong>
          </div>
          <progress
            id="usage-weekly-progress"
            max="100"
            :value="report.weekly_percent"
          />
          <p class="muted">
            Обновится {{ date.format(new Date(report.resets_at)) }}
          </p>
          <p v-if="report.limit_reached" class="error-message">
            Недельный лимит исчерпан
          </p>
        </div>
        <div class="usage-chart" :aria-busy="loading">
          <div class="usage-chart-heading">
            <h3>Расход по дням</h3>
            <div class="usage-period" role="group" aria-label="Период расхода">
              <button
                type="button"
                :aria-pressed="period === 'week'"
                @click="load('week')"
              >
                Неделя
              </button>
              <button
                type="button"
                :aria-pressed="period === 'month'"
                @click="load('month')"
              >
                Месяц
              </button>
            </div>
          </div>
          <p class="usage-chart-detail muted" aria-live="polite">
            {{
              selectedDay
                ? `${dayLabel(selectedDay.day)} · ${percent.format(selectedDay.percent)}% недельного лимита`
                : days.some((day) => day.percent > 0)
                  ? "Доля недельного лимита"
                  : "За этот период расхода пока нет"
            }}
          </p>
          <div
            class="usage-chart-scroll"
            :style="{ '--bar-count': days.length }"
          >
            <div class="usage-chart-series">
              <div class="usage-bars" role="group" aria-label="Расход по дням">
                <button
                  v-for="day in days"
                  :key="day.day"
                  type="button"
                  class="usage-bar"
                  :aria-label="`${dayLabel(day.day)}: ${percent.format(day.percent)}%`"
                  :aria-pressed="selected === day.day"
                  :title="`${dayLabel(day.day)} · ${percent.format(day.percent)}%`"
                  :style="{
                    '--bar-height': `${(100 * day.percent) / dayMax}%`,
                  }"
                  @click="selected = day.day"
                >
                  <span aria-hidden="true" />
                </button>
              </div>
              <div class="usage-axis" aria-hidden="true">
                <span v-if="firstDay">{{ dayLabel(firstDay.day) }}</span>
                <span v-if="lastDay">{{ dayLabel(lastDay.day) }}</span>
              </div>
            </div>
          </div>
        </div>
        <footer class="usage-actions">
          <p v-if="report.expires_at" class="muted">
            Pro до {{ date.format(new Date(report.expires_at)) }}
          </p>
          <AppButton v-if="report.plan === 'free'" @click="openSubscription?.()"
            >Подключить Pro</AppButton
          >
          <AppButton
            v-else-if="report.can_cancel_demo"
            variant="secondary"
            :busy="saving"
            @click="cancelDemo"
            >Перейти на Free</AppButton
          >
        </footer>
      </template>
    </section>
  </LiquidDisclosure>
</template>
