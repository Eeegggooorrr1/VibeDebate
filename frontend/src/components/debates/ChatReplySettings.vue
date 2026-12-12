<script setup lang="ts">
import { Globe, SlidersHorizontal, Check } from "@lucide/vue";
import { computed, nextTick, ref, useId, watch } from "vue";
import type { DebateModel } from "../../api/debate-contracts";

const model = defineModel<DebateModel>("model", { required: true });
const search = defineModel<boolean>("search", { required: true });
const props = defineProps<{ disabled: boolean }>();
const models = [
  { id: "deepseek-flash", name: "Flash" },
  { id: "deepseek-v4-pro", name: "Pro" },
] as const;
const selected = computed(
  () => models.find((entry) => entry.id === model.value)!.name,
);
const open = ref(false);
const trigger = ref<HTMLButtonElement>();
const optionsPanel = ref<HTMLDivElement>();
const optionsId = useId();
watch(
  () => props.disabled,
  (disabled) => {
    if (disabled) open.value = false;
  },
);

function choose(value?: DebateModel) {
  if (value) model.value = value;
  open.value = false;
  trigger.value?.focus();
}
function dismiss(event: KeyboardEvent) {
  if (!open.value) return;
  event.stopPropagation();
  choose();
}
async function toggle() {
  open.value = !open.value;
  if (open.value) {
    await nextTick();
    optionsPanel.value
      ?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')
      ?.focus();
  }
}
</script>

<template>
  <div class="chat-reply-settings" @keydown.esc="dismiss">
    <div
      v-show="open"
      :id="optionsId"
      ref="optionsPanel"
      class="chat-reply-models"
      role="group"
      aria-label="Модель ответа"
    >
      <button
        v-for="entry in models"
        :key="entry.id"
        type="button"
        :aria-pressed="model === entry.id"
        @click="choose(entry.id)"
      >
        DeepSeek {{ entry.name }}
        <Check v-if="model === entry.id" :size="14" aria-hidden="true" />
      </button>
    </div>
    <div class="chat-reply-controls">
      <button
        ref="trigger"
        type="button"
        class="icon-button chat-model-trigger"
        :aria-label="`Модель ответа: ${selected}`"
        :title="`Модель ответа: ${selected}`"
        :aria-controls="optionsId"
        :aria-expanded="open"
        :disabled="disabled"
        @click="toggle"
      >
        <SlidersHorizontal :size="16" aria-hidden="true" />
        <span>{{ selected }}</span>
      </button>
      <button
        type="button"
        class="icon-button chat-search-trigger"
        aria-label="Поиск в интернете"
        title="Поиск в интернете при необходимости"
        :aria-pressed="search"
        :disabled="disabled"
        @click="search = !search"
      >
        <Globe :size="17" aria-hidden="true" />
        <span class="chat-search-label">Поиск</span>
        <Check
          v-if="search"
          class="chat-search-indicator"
          :size="12"
          aria-hidden="true"
        />
      </button>
      <slot />
    </div>
  </div>
</template>
