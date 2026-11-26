<script setup lang="ts">
import { onMounted } from "vue";
import AutomaticDebateCard from "../../components/debates/AutomaticDebateCard.vue";
import AppButton from "../../components/ui/AppButton.vue";
import GlassPanel from "../../components/ui/GlassPanel.vue";
import { difficultyLabel } from "./personas";
import { useAutomaticDebates } from "./useAutomaticDebates";
import "../../styles/features/automatic-debates.css";

const props = defineProps<{ category?: string }>();
const { options, difficulty, loading, creating, error, load, start } =
  useAutomaticDebates(props.category);
onMounted(load);
</script>

<template>
  <section
    class="automatic-debates"
    aria-labelledby="automatic-heading"
    :aria-busy="loading || Boolean(creating)"
  >
    <GlassPanel as="header" class="automatic-toolbar">
      <div>
        <h2 id="automatic-heading">Выберите тему</h2>
        <p v-if="difficulty !== undefined" class="muted">
          Базовый оппонент ·
          {{ difficultyLabel(undefined, difficulty) }} сложность
        </p>
      </div>
      <AppButton
        variant="secondary"
        :busy="loading"
        :disabled="Boolean(creating)"
        @click="load"
      >
        {{ options.length ? "Другие темы" : "Подобрать темы" }}
      </AppButton>
    </GlassPanel>
    <p v-if="loading && !options.length" role="status" class="muted">
      Подбираем темы…
    </p>
    <p v-if="creating" role="status" class="muted">Готовим дебаты…</p>
    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
    <div v-if="options.length" class="automatic-options">
      <AutomaticDebateCard
        v-for="(option, index) in options"
        :key="option.topic_id"
        :model-value="option"
        :busy="creating === option.topic_id"
        :disabled="loading || Boolean(creating)"
        @update:model-value="options[index] = $event"
        @start="start(option)"
      />
    </div>
  </section>
</template>
