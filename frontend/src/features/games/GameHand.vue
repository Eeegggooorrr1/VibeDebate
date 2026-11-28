<script setup lang="ts">
import { Check, Flame, RotateCcw, Route, Scale } from "@lucide/vue";
import type { GameCard } from "../../api/debate-games";

defineProps<{
  cards: GameCard[];
  used: number[];
  selected: number | null;
  enabled: boolean;
}>();
defineEmits<{ select: [number: number] }>();
const tactics = {
  consequence: { title: "Последствие", icon: Flame },
  counterexample: { title: "Контрпример", icon: RotateCcw },
  alternative: { title: "Альтернатива", icon: Route },
  principle: { title: "Принцип", icon: Scale },
};
</script>

<template>
  <section class="game-hand" aria-label="Карты игрока">
    <header class="game-hand-heading">
      <h2>Ваша рука</h2>
      <span>{{ used.length }}/2 сыграно</span>
    </header>
    <div class="game-card-grid">
      <button
        v-for="card in cards"
        :key="card.number"
        type="button"
        class="game-card"
        :data-tactic="card.tactic"
        :data-played="used.includes(card.number) || undefined"
        :aria-pressed="!used.includes(card.number) && selected === card.number"
        :disabled="!enabled || used.includes(card.number)"
        @click="$emit('select', card.number)"
      >
        <span class="game-card-kind"
          ><component
            :is="tactics[card.tactic].icon"
            :size="17"
            aria-hidden="true"
          />{{ tactics[card.tactic].title }}
          <Check
            v-if="!used.includes(card.number) && selected === card.number"
            class="game-card-check"
            :size="16"
            aria-hidden="true"
          />
        </span>
        <strong>{{ card.title }}</strong>
        <span class="game-card-hint">{{ card.hint }}</span>
        <span v-if="used.includes(card.number)" class="game-card-played"
          >Сыграна</span
        >
      </button>
    </div>
  </section>
</template>
