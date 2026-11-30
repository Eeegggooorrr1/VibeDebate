<script setup lang="ts">
import { onScopeDispose, ref, shallowRef } from "vue";
import { TriangleAlert } from "@lucide/vue";
import { subscribeToAIRefusals, type AIRefusal } from "../../api/ai-refusals";
import AppButton from "./AppButton.vue";
import GlassDialog from "./GlassDialog.vue";

const refusal = shallowRef<AIRefusal>();
const open = ref(false);
const unsubscribe = subscribeToAIRefusals((notice) => {
  refusal.value = notice;
  open.value = true;
});
onScopeDispose(unsubscribe);

function dismiss() {
  open.value = false;
}
</script>

<template>
  <GlassDialog
    :model-value="open"
    :title="refusal?.title ?? ''"
    @update:model-value="dismiss"
  >
    <div class="ai-refusal-copy">
      <TriangleAlert :size="22" aria-hidden="true" />
      <p role="alert">{{ refusal?.message }}</p>
    </div>
    <AppButton variant="secondary" autofocus @click="dismiss">
      Понятно
    </AppButton>
  </GlassDialog>
</template>

<style scoped>
.ai-refusal-copy {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-block: 6px 20px;
  color: var(--color-muted);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.ai-refusal-copy svg {
  flex: none;
  margin-block-start: 2px;
  color: var(--color-error);
}
</style>
