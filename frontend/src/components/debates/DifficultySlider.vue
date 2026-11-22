<script setup lang="ts">
import { computed, useId } from "vue";
import type { Persona } from "../../api/debate-contracts";
import { difficultyLabel } from "../../features/debates/personas";
import "../../styles/components/difficulty-slider.css";

const props = defineProps<{
  modelValue: number;
  levels: number[];
  persona?: Persona;
  disabled?: boolean;
}>();
const emit = defineEmits<{ "update:modelValue": [value: number] }>();
const id = useId();
const index = computed(() =>
  Math.max(0, props.levels.indexOf(props.modelValue)),
);
const label = computed(() =>
  difficultyLabel(props.persona, props.levels[index.value] ?? 1),
);
const progress = computed(
  () => `${(100 * index.value) / Math.max(1, props.levels.length - 1)}%`,
);
function update(event: Event) {
  const level = props.levels[Number((event.target as HTMLInputElement).value)];
  if (level !== undefined) emit("update:modelValue", level);
}
</script>

<template>
  <div
    class="difficulty-slider"
    :class="{ 'difficulty-slider--disabled': disabled }"
  >
    <div class="difficulty-slider-heading">
      <label :for="id">Сложность</label>
      <output :for="id">{{ label }}</output>
    </div>
    <div class="difficulty-track" :style="{ '--difficulty-fill': progress }">
      <div class="difficulty-stops" aria-hidden="true">
        <i
          v-for="(level, n) in levels"
          :key="level"
          :class="{ 'is-active': n <= index }"
        />
      </div>
      <input
        :id="id"
        type="range"
        min="0"
        :max="Math.max(0, levels.length - 1)"
        step="1"
        :value="index"
        :aria-valuetext="label"
        :disabled="disabled || levels.length < 2"
        @input="update"
      />
    </div>
    <div class="difficulty-endpoints" aria-hidden="true">
      <span>{{ difficultyLabel(persona, levels[0] ?? 1) }}</span>
      <span>{{ difficultyLabel(persona, levels.at(-1) ?? 1) }}</span>
    </div>
  </div>
</template>
