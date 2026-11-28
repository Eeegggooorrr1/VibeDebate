<script setup lang="ts">
import { onMounted, ref } from "vue";
import { Plus, Trash2 } from "@lucide/vue";
import ArchiveDialog from "../components/debates/ArchiveDialog.vue";
import GameHistory from "../features/games/GameHistory.vue";
import { RouterLink } from "vue-router";
import GlassPanel from "../components/ui/GlassPanel.vue";
import AppButton from "../components/ui/AppButton.vue";
import { request } from "../api/http";
import { failure } from "../api/debates";
import type { Debate } from "../api/debate-contracts";
const debates = ref<Debate[]>([]),
  loading = ref(false),
  error = ref(""),
  more = ref(true);
async function load(reset = false) {
  if (loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    const page = await request<Debate[]>(
      `/debates?limit=20&offset=${reset ? 0 : debates.value.length}`,
    );
    debates.value = reset ? page : [...debates.value, ...page];
    more.value = page.length === 20;
  } catch (e) {
    error.value = failure(e);
  } finally {
    loading.value = false;
  }
}
const archiveTarget = ref<{ id: string; kind: "debates"; title: string }>();
function archived() {
  debates.value = debates.value.filter((d) => d.id !== archiveTarget.value?.id);
  void load(true);
}
onMounted(() => load(true));
</script>
<template>
  <main class="debate-page">
    <ArchiveDialog
      :target="archiveTarget"
      @close="archiveTarget = undefined"
      @archived="archived"
    />
    <header class="debate-heading dashboard-heading">
      <h1>Мои дебаты</h1>
      <RouterLink
        class="app-button app-button--primary debate-add-button"
        to="/debates/new"
        aria-label="Новые дебаты"
        title="Новые дебаты"
      >
        <Plus :size="24" aria-hidden="true" />
      </RouterLink>
    </header>
    <p v-if="error" role="alert" class="error-message">
      {{ error }} <button @click="load(!debates.length)">Повторить</button>
    </p>
    <GlassPanel class="debate-list" aria-label="Список дебатов">
      <p v-if="!loading && !error && !debates.length" class="empty-state">
        Здесь появятся дебаты в автоматическом и продвинутом режимах.
      </p>
      <GlassPanel
        as="article"
        inset
        v-for="debate in debates"
        :key="debate.id"
        class="debate-row"
      >
        <RouterLink :to="`/debates/${debate.id}`" class="debate-row-content"
          ><div>
            <h2>{{ debate.topic_title }}</h2>
            <p>{{ debate.user_position }}</p>
          </div>
          <span>{{
            new Date(debate.created_at).toLocaleDateString("ru-RU")
          }}</span></RouterLink
        ><button
          class="icon-button"
          :aria-label="`Удалить дебаты: ${debate.topic_title}`"
          @click="
            archiveTarget = {
              id: debate.id,
              kind: 'debates',
              title: debate.topic_title,
            }
          "
        >
          <Trash2 :size="18" />
        </button>
      </GlassPanel>
      <p v-if="loading" class="empty-state" role="status">Загружаем дебаты…</p>
    </GlassPanel>
    <AppButton
      v-if="more && debates.length"
      variant="secondary"
      :busy="loading"
      @click="load()"
      >Показать ещё</AppButton
    >
    <GameHistory title="Игровые партии" />
  </main>
</template>
