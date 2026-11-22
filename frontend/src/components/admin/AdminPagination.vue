<script setup lang="ts">
import { ChevronLeft, ChevronRight } from "@lucide/vue";
import { number } from "../../features/admin/format";
defineProps<{ page: number; total: number; size: number; busy: boolean }>();
defineEmits<{ change: [page: number] }>();
</script>

<template>
  <nav
    v-if="total > size || page > 0"
    class="admin-pagination"
    aria-label="Страницы результатов"
  >
    <button
      type="button"
      class="icon-button"
      aria-label="Предыдущая страница"
      :disabled="busy || page === 0"
      @click="$emit('change', page - 1)"
    >
      <ChevronLeft :size="18" aria-hidden="true" />
    </button>
    <span
      >{{ total ? number(page * size + 1) : "0" }}–{{
        number(Math.min(total, (page + 1) * size))
      }}
      из {{ number(total) }}</span
    >
    <button
      type="button"
      class="icon-button"
      aria-label="Следующая страница"
      :disabled="busy || (page + 1) * size >= total"
      @click="$emit('change', page + 1)"
    >
      <ChevronRight :size="18" aria-hidden="true" />
    </button>
  </nav>
</template>
