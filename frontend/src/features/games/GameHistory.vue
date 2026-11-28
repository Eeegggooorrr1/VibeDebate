<script setup lang="ts">
import { onMounted, ref, useId } from "vue";
import { ArrowRight } from "@lucide/vue";
import AppButton from "../../components/ui/AppButton.vue";
import GlassPanel from "../../components/ui/GlassPanel.vue";
import {
  gameFailure,
  recentGames,
  type GameSummary,
} from "../../api/debate-games";
import "../../styles/features/games.css";

defineProps<{ title: string }>();

const titleId = useId();
const games = ref<GameSummary[]>([]);
const loading = ref(false);
const more = ref(false);
const error = ref("");
const pageSize = 20;

async function load() {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const page = await recentGames(pageSize, games.value.length);
    games.value.push(...page);
    more.value = page.length === pageSize;
  } catch (reason) {
    error.value = gameFailure(reason);
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>

<template>
  <section
    v-if="games.length || error"
    class="game-history"
    :aria-labelledby="titleId"
  >
    <h2 :id="titleId">{{ title }}</h2>
    <GlassPanel v-for="game in games" :key="game.id" inset>
      <RouterLink
        :to="{ name: 'game', params: { id: game.id } }"
        class="game-history-link"
      >
        <div>
          <strong>{{ game.topic_title }}</strong>
          <p class="muted">{{ game.player_position }}</p>
        </div>
        <span>{{ game.completed ? "Вердикт" : "Продолжить" }}</span>
        <ArrowRight :size="17" aria-hidden="true" />
      </RouterLink>
    </GlassPanel>
    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
    <AppButton
      v-if="more || error"
      variant="quiet"
      :busy="loading"
      @click="load"
    >
      {{ error ? "Повторить" : "Показать ещё" }}
    </AppButton>
  </section>
</template>
