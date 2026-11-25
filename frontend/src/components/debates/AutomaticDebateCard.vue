<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import type { BasicDebateOption } from "../../api/automatic-debates";
import AppButton from "../ui/AppButton.vue";

const draft = defineModel<BasicDebateOption>({ required: true });
defineProps<{ busy: boolean; disabled: boolean }>();
defineEmits<{ start: [] }>();
const editing = ref(false);
const titleField = ref<HTMLInputElement>();
const editButton = ref<HTMLElement>();
const valid = computed(() => {
  const { topic_title, user_position, opponent_position } = draft.value;
  const user = user_position.trim().toLowerCase();
  const opponent = opponent_position.trim().toLowerCase();
  return Boolean(topic_title.trim() && user && opponent && user !== opponent);
});

async function toggleEdit() {
  editing.value = !editing.value;
  await nextTick();
  if (editing.value) titleField.value?.focus();
  else editButton.value?.focus();
}
</script>

<template>
  <article
    class="automatic-option"
    :aria-labelledby="`draft-${draft.topic_id}`"
  >
    <header class="automatic-option-heading">
      <h3 :id="`draft-${draft.topic_id}`">{{ draft.topic_title }}</h3>
      <span class="muted">{{ draft.category }}</span>
    </header>
    <fieldset v-if="editing" class="automatic-edit" :disabled="disabled">
      <legend class="sr-only">Редактирование темы и позиций</legend>
      <label
        >Формулировка темы<input
          ref="titleField"
          v-model="draft.topic_title"
          class="text-input"
          maxlength="500"
      /></label>
      <label
        >Ваша позиция<textarea
          v-model="draft.user_position"
          class="text-input"
          maxlength="4000"
          rows="3"
        />
      </label>
      <label
        >Позиция оппонента<textarea
          v-model="draft.opponent_position"
          class="text-input"
          maxlength="4000"
          rows="3"
        />
      </label>
      <p v-if="!valid" class="error-message">
        Заполните тему и две разные позиции.
      </p>
    </fieldset>
    <dl v-else class="automatic-positions">
      <div>
        <dt>Ваша позиция</dt>
        <dd>{{ draft.user_position }}</dd>
      </div>
      <div>
        <dt>Позиция оппонента</dt>
        <dd>{{ draft.opponent_position }}</dd>
      </div>
    </dl>
    <footer class="automatic-option-actions">
      <button
        ref="editButton"
        class="app-button app-button--quiet"
        type="button"
        :disabled="disabled || (editing && !valid)"
        @click="toggleEdit"
      >
        {{ editing ? "Готово" : "Редактировать" }}
      </button>
      <AppButton
        :busy="busy"
        :disabled="disabled || !valid"
        @click="$emit('start')"
        >Начать дебаты</AppButton
      >
    </footer>
  </article>
</template>
