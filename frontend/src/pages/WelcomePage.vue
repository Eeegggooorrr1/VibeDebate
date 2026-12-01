<script setup lang="ts">
import { ref } from "vue";
import { ArrowUpRight } from "@lucide/vue";
import AppButton from "../components/ui/AppButton.vue";
import GuestDebate from "../features/guest/GuestDebate.vue";
import { useSession } from "../auth/session";
import "../styles/features/guest-debate.css";

const session = useSession();
const busy = ref(false);
const error = ref("");
const authInChat = ref(false);

async function authenticate(kind: "login" | "register", inChat = false) {
  if (busy.value) return;
  authInChat.value = inChat;
  busy.value = true;
  error.value = "";
  try {
    await session[kind]();
  } catch {
    error.value = "Не удалось открыть страницу входа.";
    busy.value = false;
  }
}
</script>
<template>
  <main class="guest-landing">
    <div class="guest-intro">
      <h1>Поспорьте<br />о чём угодно.</h1>
      <p class="guest-intro-copy">
        Выберите сторону и начните с одного аргумента.
      </p>
      <div class="guest-auth">
        <AppButton
          variant="secondary"
          :busy="busy && !authInChat"
          :disabled="busy"
          @click="authenticate('register')"
        >
          Создать аккаунт
        </AppButton>
        <AppButton
          variant="quiet"
          :disabled="busy"
          @click="authenticate('login')"
        >
          Войти
        </AppButton>
      </div>
      <p
        v-if="!authInChat && (error || session.error.value)"
        class="error-message"
        role="alert"
      >
        {{ error || session.error.value }}
      </p>
    </div>
    <GuestDebate>
      <template #registration="{ dailyLimit }">
        <AppButton
          :busy="busy && authInChat"
          :disabled="busy"
          @click="authenticate('register', true)"
        >
          {{ dailyLimit ? "Продолжить с аккаунтом" : "Узнать" }}
          <ArrowUpRight :size="18" aria-hidden="true" />
        </AppButton>
        <p v-if="authInChat && error" class="error-message" role="alert">
          {{ error }}
        </p>
      </template>
    </GuestDebate>
  </main>
</template>
