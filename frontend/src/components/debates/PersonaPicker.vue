<script setup lang="ts">
import type { Persona } from "../../api/debate-contracts";
import { personaImage } from "../../features/debates/personas";
import "../../styles/components/difficulty-slider.css";
defineProps<{ modelValue: string; personas: Persona[]; disabled?: boolean }>();
defineEmits<{ "update:modelValue": [id: string] }>();
</script>

<template>
  <div class="persona-picker" role="group" aria-label="Оппонент">
    <button
      v-for="p in personas"
      :key="p.id"
      type="button"
      class="layer-choice persona-choice"
      :aria-pressed="modelValue === p.id"
      :disabled="disabled"
      @click="$emit('update:modelValue', p.id)"
    >
      <img :src="personaImage(p)" alt="" width="48" height="48" />
      <span class="persona-choice-copy"
        ><strong>{{ p.name }}</strong
        ><span>{{ p.description }}</span></span
      >
    </button>
  </div>
</template>
