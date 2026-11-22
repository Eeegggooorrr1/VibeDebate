<script setup lang="ts">
import { computed } from "vue";
import type {
  DashboardReport,
  UsageDimension,
  UsageQuery,
  UsageReport,
} from "../../api/admin-contracts";
import {
  labelKey,
  latency,
  number,
  percent,
  shortNumber,
  tokens,
} from "../../features/admin/format";
import AdminChart from "./AdminChart.vue";
import AdminRank from "./AdminRank.vue";
const props = defineProps<{
  dashboard?: DashboardReport;
  usage?: UsageReport;
  usageBusy: boolean;
  usageError: string;
}>();
const filters = defineModel<Omit<UsageQuery, "date_from" | "date_to">>(
  "filters",
  { required: true },
);
defineEmits<{ retry: [] }>();
const dimensions: [UsageDimension, string][] = [
  ["operation", "Операция"],
  ["model", "Модель"],
  ["provider", "Провайдер"],
  ["status", "Статус"],
];
const issueRows = computed(
  () =>
    props.dashboard?.issues.map((row) => ({
      ...row,
      label: labelKey(row.key),
      value: row.count,
    })) ?? [],
);
function options(key: UsageDimension) {
  const selected = filters.value[key];
  return [
    ...new Set([
      ...(props.usage?.options[key] ?? []),
      ...(selected ? [selected] : []),
    ]),
  ];
}
</script>

<template>
  <section
    v-if="dashboard"
    class="admin-section"
    aria-labelledby="admin-activity-title"
  >
    <h2 id="admin-activity-title">Активность</h2>
    <div class="admin-chart-grid">
      <AdminChart
        title="Активные пользователи"
        unit="Уникальные авторы за день"
        :value="number(dashboard.totals.active_users)"
        :days="dashboard.days.map((d) => d.day)"
        :series="[
          {
            label: 'За день',
            values: dashboard.days.map((d) => d.active_users),
          },
        ]"
      />
      <AdminChart
        title="Новые чаты"
        kind="line"
        :value="number(dashboard.totals.chats)"
        :days="dashboard.days.map((d) => d.day)"
        :series="[
          {
            label: 'Чаты',
            values: dashboard.days.map((d) => d.chats),
            tone: 'sage',
          },
        ]"
      />
    </div>
    <dl class="admin-stat-grid admin-inset">
      <div>
        <dt>Регистрации</dt>
        <dd>{{ number(dashboard.totals.registrations) }}</dd>
      </div>
      <div>
        <dt>Дебаты</dt>
        <dd>{{ number(dashboard.totals.debates) }}</dd>
      </div>
      <div>
        <dt>Реплики</dt>
        <dd>{{ number(dashboard.totals.messages) }}</dd>
      </div>
      <div>
        <dt>Освоенные чаты</dt>
        <dd>{{ number(dashboard.totals.mastered_chats) }}</dd>
      </div>
    </dl>
  </section>

  <section class="admin-section" aria-labelledby="admin-ai-title">
    <h2 id="admin-ai-title">Использование ИИ</h2>
    <details class="admin-module admin-disclosure">
      <summary>
        Фильтры ИИ
        <small v-if="dimensions.some(([key]) => filters[key])">Активны</small>
      </summary>
      <div class="admin-filter-grid">
        <label v-for="[key, title] in dimensions" :key="key" class="admin-field"
          >{{ title }}
          <select v-model="filters[key]" :aria-label="title">
            <option value="">Все</option>
            <option
              v-for="option in options(key)"
              :key="option"
              :value="option"
            >
              {{ labelKey(option) }}
            </option>
          </select>
        </label>
      </div>
    </details>
    <p v-if="usageError" role="alert" class="admin-error">
      {{ usageError }}
      <button class="admin-quiet" type="button" @click="$emit('retry')">
        Повторить
      </button>
    </p>
    <p v-else-if="usageBusy && !usage" class="admin-muted" role="status">
      Загрузка статистики ИИ…
    </p>
    <template v-if="usage">
      <div class="admin-chart-grid" :aria-busy="usageBusy">
        <AdminChart
          wide
          title="Расход токенов"
          unit="Вход и выход"
          :value="shortNumber(tokens(usage.totals))"
          :days="usage.days.map((d) => d.day)"
          :series="[
            { label: 'Вход', values: usage.days.map((d) => d.input_tokens) },
            {
              label: 'Выход',
              tone: 'bronze',
              values: usage.days.map((d) => d.output_tokens),
            },
          ]"
        />
        <AdminChart
          title="Вызовы ИИ"
          :value="number(usage.totals.requests)"
          :days="usage.days.map((d) => d.day)"
          :series="[
            {
              label: 'Завершены',
              tone: 'sage',
              values: usage.days.map((d) => d.completed),
            },
            {
              label: 'Остальные',
              tone: 'bronze',
              values: usage.days.map((d) => d.requests - d.completed),
            },
          ]"
        />
        <AdminChart
          title="Ошибки и отказы"
          :value="number(usage.totals.failed + usage.totals.blocked)"
          :days="usage.days.map((d) => d.day)"
          :series="[
            {
              label: 'Ошибки',
              tone: 'coral',
              values: usage.days.map((d) => d.failed),
            },
            {
              label: 'Отказы фильтра',
              tone: 'bronze',
              values: usage.days.map((d) => d.blocked),
            },
          ]"
        />
      </div>
      <dl class="admin-stat-grid admin-inset">
        <div>
          <dt>Задержка p95</dt>
          <dd>{{ latency(usage.totals.p95_latency_ms) }}</dd>
        </div>
        <div>
          <dt>Вход из кэша</dt>
          <dd>
            {{
              percent(
                usage.totals.cached_input_tokens,
                usage.totals.input_tokens,
              )
            }}
          </dd>
        </div>
        <div>
          <dt>Вызовы с учётом токенов</dt>
          <dd>
            {{ percent(usage.totals.usage_reported, usage.totals.requests) }}
          </dd>
        </div>
        <div>
          <dt>Стоимость по журналу</dt>
          <dd v-if="!usage.costs.length">—</dd>
          <dd
            v-for="cost in usage.costs"
            :key="`${cost.currency}-${cost.estimated}`"
            :title="`${number(cost.requests)} вызовов`"
          >
            {{ cost.estimated ? "≈" : ""
            }}{{
              Number(cost.amount).toLocaleString("ru-RU", {
                maximumFractionDigits: 6,
              })
            }}
            {{ cost.currency }}
          </dd>
        </div>
      </dl>
      <section
        class="admin-module admin-breakdown"
        aria-labelledby="admin-breakdown-title"
      >
        <div class="admin-module-head">
          <h3 id="admin-breakdown-title">Разбивка расхода</h3>
          <div class="admin-filter-inline">
            <label class="admin-field"
              >Группировка<select v-model="filters.group_by">
                <option
                  v-for="[key, title] in dimensions"
                  :key="key"
                  :value="key"
                >
                  {{ title }}
                </option>
              </select></label
            >
            <label class="admin-field"
              >Сортировка<select v-model="filters.sort">
                <option value="tokens">Токены</option>
                <option value="requests">Вызовы</option>
                <option value="failed">Ошибки</option>
                <option value="latency">Задержка</option>
              </select></label
            >
          </div>
        </div>
        <p v-if="!usage.groups.length" class="admin-muted">
          Вызовов по этим фильтрам нет.
        </p>
        <div v-else class="admin-table-frame">
          <table class="admin-table">
            <thead>
              <tr>
                <th scope="col">Группа</th>
                <th scope="col">Вызовы</th>
                <th scope="col">Вход</th>
                <th scope="col">Выход</th>
                <th scope="col">Ошибки</th>
                <th scope="col">p95</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in usage.groups" :key="row.key">
                <th scope="row">{{ labelKey(row.key) }}</th>
                <td>{{ number(row.requests) }}</td>
                <td>{{ number(row.input_tokens) }}</td>
                <td>{{ number(row.output_tokens) }}</td>
                <td>{{ number(row.failed) }}</td>
                <td>{{ latency(row.p95_latency_ms) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </section>

  <section
    v-if="dashboard"
    class="admin-section"
    aria-labelledby="admin-review-title"
  >
    <h2 id="admin-review-title">Разбор аргументации</h2>
    <div class="admin-chart-grid">
      <AdminChart
        title="Анализы реплик"
        :value="number(dashboard.totals.analyses)"
        :days="dashboard.days.map((d) => d.day)"
        :series="[
          {
            label: 'Готовы',
            tone: 'sage',
            values: dashboard.days.map((d) => d.analyses),
          },
          {
            label: 'С ошибкой',
            tone: 'coral',
            values: dashboard.days.map((d) => d.analysis_failures),
          },
        ]"
      />
      <AdminRank title="Частые замечания" :rows="issueRows.slice(0, 5)" />
    </div>
  </section>
</template>
