<script setup lang="ts">
import { computed } from "vue";
import { dollars, number } from "../../features/admin/format";
const props = defineProps<{
  rows: { key: string; value: number; label: string }[];
  title: string;
  money?: boolean;
}>();
const max = computed(
  () => Math.max(0, ...props.rows.map((row) => row.value)) || 1,
);
</script>

<template>
  <section class="admin-module admin-rank">
    <h3>{{ title }}</h3>
    <p v-if="!rows.length" class="admin-muted">За этот период данных нет.</p>
    <ul v-else>
      <li v-for="row in rows" :key="row.key">
        <span>{{ row.label }}</span
        ><strong>{{ (money ? dollars : number)(row.value) }}</strong>
        <span class="admin-rank-track" aria-hidden="true"
          ><span :style="{ width: `${(100 * row.value) / max}%` }"
        /></span>
      </li>
    </ul>
  </section>
</template>
