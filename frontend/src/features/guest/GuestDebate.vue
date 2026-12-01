<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref } from "vue";
import { ArrowUp } from "@lucide/vue";
import { findAIRefusal } from "../../api/ai-refusals";
import { askGuestOpponent } from "../../api/guest-debates";
import { ApiError } from "../../api/http";
import AppButton from "../../components/ui/AppButton.vue";
import GlassPanel from "../../components/ui/GlassPanel.vue";
import { solveGuestChallenge } from "./verification";

const questions = [
  "Как вы считаете, должно ли высшее образование быть бесплатным?",
  "Стоит ли переходить на четырёхдневную рабочую неделю?",
  "Должен ли городской транспорт быть бесплатным?",
  "Нужно ли отменить школьные оценки?",
  "Стоит ли закрывать центр города для личных автомобилей?",
  "Нужно ли разрешать телефоны на школьных уроках?",
] as const;

const question = questions[Math.floor(Math.random() * questions.length)]!;
const draft = ref("");
const argument = ref("");
const reply = ref("");
const followup = ref("");
const sending = ref(false);
const verifying = ref(false);
const dailyLimit = ref(false);
const error = ref("");
const composer = ref<HTMLTextAreaElement>();
const invitation = ref<HTMLElement>();
const request = new AbortController();

onBeforeUnmount(() => request.abort());

async function firstReply(text: string) {
  try {
    return await askGuestOpponent(question, text, request.signal);
  } catch (reason) {
    if (
      !(reason instanceof ApiError) ||
      reason.code !== "guest_challenge_required"
    ) {
      throw reason;
    }
    verifying.value = true;
    const proof = await solveGuestChallenge(request);
    verifying.value = false;
    return askGuestOpponent(question, text, request.signal, proof);
  }
}

async function send() {
  const text = draft.value.trim();
  if (!text || sending.value || followup.value || dailyLimit.value) return;

  draft.value = "";
  error.value = "";
  if (reply.value) {
    followup.value = text;
    await nextTick();
    invitation.value?.focus();
    return;
  }

  argument.value = text;
  sending.value = true;
  try {
    reply.value = await firstReply(text);
  } catch (reason) {
    if (request.signal.aborted) return;
    if (
      reason instanceof ApiError &&
      reason.code === "guest_daily_budget_exhausted"
    ) {
      dailyLimit.value = true;
      await nextTick();
      invitation.value?.querySelector("button")?.focus();
      return;
    }
    argument.value = "";
    draft.value = text;
    if (reason instanceof ApiError && findAIRefusal(reason.code)) return;
    error.value =
      reason instanceof Error && !(reason instanceof TypeError)
        ? reason.message
        : "Нет связи с оппонентом. Попробуйте отправить аргумент ещё раз.";
  } finally {
    if (!request.signal.aborted) {
      sending.value = false;
      verifying.value = false;
      await nextTick();
      if (document.activeElement === document.body) composer.value?.focus();
    }
  }
}

function enter(event: KeyboardEvent) {
  if (event.isComposing || event.shiftKey) return;
  event.preventDefault();
  void send();
}
</script>

<template>
  <GlassPanel class="guest-chat" aria-labelledby="guest-chat-title">
    <header class="guest-chat-header">
      <h2 id="guest-chat-title">Пробные дебаты</h2>
    </header>
    <div class="guest-transcript" role="log" aria-label="Диалог с оппонентом">
      <article class="guest-turn guest-opening">
        <h3>Оппонент</h3>
        <p>{{ question }}</p>
      </article>
      <article v-if="argument" class="guest-turn guest-turn-user">
        <h3>Вы</h3>
        <p>{{ argument }}</p>
      </article>
      <article v-if="reply" class="guest-turn">
        <h3>Оппонент</h3>
        <p>{{ reply }}</p>
      </article>
      <p v-else-if="sending" class="guest-thinking" role="status">
        {{ verifying ? "Проверяем запрос…" : "Оппонент отвечает…" }}
      </p>
      <article v-if="followup" class="guest-turn guest-turn-user">
        <h3>Вы</h3>
        <p>{{ followup }}</p>
      </article>
      <article v-if="followup" class="guest-turn">
        <h3>Оппонент</h3>
        <p>
          Хотите узнать, где в вашем аргументе могут быть ошибки и неточности?
        </p>
      </article>
    </div>

    <form
      v-if="!followup && !dailyLimit"
      class="guest-composer"
      @submit.prevent="send"
    >
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      <div class="guest-composer-controls">
        <label class="sr-only" for="guest-argument">Ваш аргумент</label>
        <textarea
          id="guest-argument"
          ref="composer"
          v-model="draft"
          class="text-input"
          rows="2"
          maxlength="1200"
          placeholder="Ваш аргумент"
          :disabled="sending"
          @keydown.enter="enter"
        />
        <AppButton
          type="submit"
          class="guest-send"
          aria-label="Отправить"
          :busy="sending"
          :disabled="!draft.trim()"
        >
          <ArrowUp v-if="!sending" :size="21" aria-hidden="true" />
        </AppButton>
      </div>
    </form>
    <div v-else ref="invitation" class="guest-invitation" tabindex="-1">
      <p v-if="dailyLimit" class="guest-limit-message" role="status">
        Пробные ответы на сегодня закончились.
      </p>
      <slot name="registration" :daily-limit="dailyLimit" />
    </div>
  </GlassPanel>
</template>
