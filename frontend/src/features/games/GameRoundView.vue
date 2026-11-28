<script setup lang="ts">
import MessageContent from "../../components/ui/MessageContent.vue";
import type { GameRound } from "../../api/debate-games";

defineProps<{ round: GameRound }>();
</script>

<template>
  <section class="game-exchange" :aria-label="`Реплики раунда ${round.number}`">
    <article
      class="message"
      :class="{ 'message-user': round.initiator === 'player' }"
    >
      <header class="game-message-heading">
        <h3>{{ round.initiator === "player" ? "Вы" : "Оппонент" }}</h3>
        <span>{{ round.card_title }}</span>
      </header>
      <MessageContent :content="round.argument" />
    </article>
    <article
      v-if="round.rebuttal"
      class="message"
      :class="{ 'message-user': round.initiator === 'opponent' }"
    >
      <header class="game-message-heading">
        <h3>{{ round.initiator === "player" ? "Оппонент" : "Вы" }}</h3>
      </header>
      <MessageContent :content="round.rebuttal" />
    </article>
  </section>
</template>
