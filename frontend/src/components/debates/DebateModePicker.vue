<script setup lang="ts">
import {
  ArrowRight,
  SlidersHorizontal,
  Swords,
  WandSparkles,
} from "@lucide/vue";
import GlassPanel from "../ui/GlassPanel.vue";
</script>

<template>
  <GlassPanel class="debate-mode-panel" aria-labelledby="debate-mode-title">
    <h2 id="debate-mode-title">Выберите режим</h2>
    <div class="debate-mode-options">
      <RouterLink to="/debates/new?mode=auto" class="debate-mode-option">
        <WandSparkles :size="23" aria-hidden="true" />
        <div>
          <strong>Автоматический</strong>
          <span
            >Получите три темы с готовыми позициями и подходящей
            сложностью.</span
          >
        </div>
        <ArrowRight :size="18" aria-hidden="true" />
      </RouterLink>
      <RouterLink to="/debates/new?mode=advanced" class="debate-mode-option">
        <SlidersHorizontal :size="23" aria-hidden="true" />
        <div>
          <strong>Продвинутый</strong>
          <span>Выберите тему, свою позицию, оппонента и сложность.</span>
        </div>
        <ArrowRight :size="18" aria-hidden="true" />
      </RouterLink>
      <RouterLink :to="{ name: 'game-lobby' }" class="debate-mode-option">
        <Swords :size="23" aria-hidden="true" />
        <div>
          <strong>Игровой</strong>
          <span
            >Разыграйте карты аргументов в четырёх раундах и получите вердикт
            судьи.</span
          >
        </div>
        <ArrowRight :size="18" aria-hidden="true" />
      </RouterLink>
    </div>
  </GlassPanel>
</template>
