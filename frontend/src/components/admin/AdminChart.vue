<script setup lang="ts">
import { computed, ref, watchEffect } from "vue";
import {
  dollars,
  labelDay,
  number,
  shortNumber,
} from "../../features/admin/format";

const props = defineProps<{
  title: string;
  value: string;
  unit?: string;
  days: string[];
  series: {
    label: string;
    values: number[];
    tone?: "copper" | "sage" | "bronze" | "coral";
  }[];
  kind?: "bars" | "line";
  wide?: boolean;
  money?: boolean;
}>();
const host = ref<HTMLElement>();
const width = ref(360);
const selected = ref<number>();
const height = 123;
const bottom = 96;
const highest = computed(
  () =>
    Math.max(
      0,
      ...props.days.map((_, i) =>
        props.series.reduce(
          (total, series) => total + (series.values[i] ?? 0),
          0,
        ),
      ),
    ) || 1,
);
const ceiling = computed(() => {
  const unit = 10 ** Math.floor(Math.log10(highest.value));
  return (
    [1, 2, 2.5, 5, 10].map((x) => x * unit).find((x) => x >= highest.value) ??
    highest.value
  );
});
const ticks = computed(() => [0, ceiling.value / 2, ceiling.value]);
const tickLabel = (tick: number) =>
  props.money ? dollars(tick) : shortNumber(tick);
const left = computed(() =>
  Math.max(37, ...ticks.value.map((tick) => 9 + tickLabel(tick).length * 7)),
);
const right = computed(() => width.value - 10);
const step = computed(
  () => (right.value - left.value) / Math.max(props.days.length, 1),
);
const x = (i: number) => left.value + step.value * (i + 0.5);
const y = (value: number) => bottom - ((bottom - 11) * value) / ceiling.value;
const barWidth = computed(() => Math.min(34, step.value * 0.72));
const labels = computed(() => {
  const last = props.days.length - 1;
  const count = Math.max(
    2,
    Math.min(7, Math.floor((right.value - left.value) / 65)),
  );
  return [
    ...new Set(
      Array.from({ length: count }, (_, i) =>
        Math.round((i * last) / (count - 1)),
      ),
    ),
  ].filter((i) => i >= 0);
});
const bars = computed(() =>
  props.days.flatMap((_, i) => {
    let stack = 0;
    return props.series.map((series, j) => {
      const value = series.values[i] ?? 0;
      const start = stack;
      stack += value;
      return {
        id: `${i}-${j}`,
        x: x(i) - barWidth.value / 2,
        y: y(stack),
        height: y(start) - y(stack),
        tone: series.tone ?? "copper",
      };
    });
  }),
);
const dayIndex = computed(() =>
  selected.value === undefined
    ? undefined
    : Math.min(selected.value, props.days.length - 1),
);
function pick(event: PointerEvent) {
  if (!props.days.length) return;
  const bounds = (event.currentTarget as SVGSVGElement).getBoundingClientRect();
  selected.value = Math.max(
    0,
    Math.min(
      props.days.length - 1,
      Math.floor((event.clientX - bounds.left - left.value) / step.value),
    ),
  );
}
function move(delta: number) {
  if (props.days.length)
    selected.value = Math.max(
      0,
      Math.min(
        props.days.length - 1,
        (dayIndex.value ?? (delta > 0 ? -1 : props.days.length)) + delta,
      ),
    );
}
watchEffect((cleanup) => {
  if (!host.value) return;
  const observer = new ResizeObserver(([entry]) => {
    if (entry) width.value = Math.max(180, Math.floor(entry.contentRect.width));
  });
  observer.observe(host.value);
  cleanup(() => observer.disconnect());
});
</script>

<template>
  <article class="admin-chart" :class="{ 'admin-chart-wide': wide }">
    <div class="admin-chart-heading">
      <div>
        <h3>{{ title }}</h3>
        <small v-if="unit">{{ unit }}</small>
      </div>
      <strong>{{ value }}</strong>
    </div>
    <div ref="host" class="admin-plot">
      <svg
        :viewBox="`0 0 ${width} ${height}`"
        height="123"
        width="100%"
        role="img"
        :aria-label="`${title} по дням. Стрелки выбирают дату.`"
        tabindex="0"
        @pointermove="pick"
        @pointerdown="pick"
        @pointerleave="selected = undefined"
        @keydown.left.prevent="move(-1)"
        @keydown.right.prevent="move(1)"
        @keydown.esc="selected = undefined"
      >
        <g v-for="tick in ticks" :key="tick">
          <line :x1="left" :x2="right" :y1="y(tick)" :y2="y(tick)" />
          <text :x="left - 7" :y="y(tick) + 4" text-anchor="end">
            {{ tickLabel(tick) }}
          </text>
        </g>
        <template v-if="kind === 'line'">
          <polyline
            v-for="entry in series"
            :key="entry.label"
            :class="`admin-mark-${entry.tone ?? 'sage'}`"
            :points="entry.values.map((v, i) => `${x(i)},${y(v)}`).join(' ')"
          />
          <template v-if="days.length <= 20">
            <g v-for="entry in series" :key="`points-${entry.label}`">
              <circle
                v-for="(value, i) in entry.values"
                :key="i"
                :cx="x(i)"
                :cy="y(value)"
                r="2.6"
                :class="`admin-mark-${entry.tone ?? 'sage'}`"
              />
            </g>
          </template>
          <circle
            v-if="dayIndex !== undefined && dayIndex >= 0"
            :cx="x(dayIndex)"
            :cy="y(series[0]?.values[dayIndex] ?? 0)"
            r="3.5"
            class="admin-mark-sage"
          />
        </template>
        <template v-else>
          <rect
            v-for="bar in bars"
            :key="bar.id"
            :x="bar.x"
            :y="bar.y"
            :height="bar.height"
            :width="barWidth"
            :class="`admin-mark-${bar.tone}`"
          />
        </template>
        <text
          v-for="i in labels"
          :key="`day-${i}`"
          :x="
            i === days.length - 1 && i > 0 ? Math.min(x(i), width - 24) : x(i)
          "
          y="118"
          text-anchor="middle"
        >
          {{ labelDay(days[i]!) }}
        </text>
        <line
          v-if="dayIndex !== undefined && dayIndex >= 0"
          class="admin-chart-guide"
          :x1="x(dayIndex)"
          :x2="x(dayIndex)"
          y1="10"
          :y2="bottom"
        />
      </svg>
    </div>
    <div class="admin-chart-foot">
      <template v-if="dayIndex !== undefined && days[dayIndex]"
        >{{ labelDay(days[dayIndex]!) }} ·
        {{
          series
            .map(
              (s) =>
                `${s.label} ${(money ? dollars : number)(s.values[dayIndex!] ?? 0)}`,
            )
            .join(" · ")
        }}</template
      ><template v-else
        ><span v-for="entry in series" :key="entry.label"
          ><i
            :class="`admin-dot-${entry.tone ?? (kind === 'line' ? 'sage' : 'copper')}`"
          />{{ entry.label }}</span
        ></template
      >
    </div>
  </article>
</template>
