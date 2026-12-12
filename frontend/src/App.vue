<script setup lang="ts">
import { RouterView, useRouter } from "vue-router";

import { computed, provide, watch } from "vue";
import { X } from "@lucide/vue";

import { useSession } from "./auth/session";

import { useProfile } from "./features/profile/useProfile";
import { useUsage } from "./features/profile/useUsage";
import {
  openSubscriptionKey,
  useSubscriptionOffer,
} from "./features/profile/useSubscriptionOffer";
import SubscriptionDialog from "./features/profile/SubscriptionDialog.vue";
import AIRefusalDialog from "./components/ui/AIRefusalDialog.vue";
import AppButton from "./components/ui/AppButton.vue";
import GlassPanel from "./components/ui/GlassPanel.vue";

const router = useRouter();

const { authenticated } = useSession();
const { profile } = useProfile();
const { free, setOwner } = useUsage();
const owner = computed(() =>
  authenticated.value && profile.value?.onboardingCompleted
    ? profile.value.id
    : undefined,
);
const subscription = useSubscriptionOffer(owner);
const { open, offer, dismiss, show } = subscription;
watch(owner, setOwner, { immediate: true });
provide(openSubscriptionKey, show);
const resetDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  hour: "2-digit",
  minute: "2-digit",
});

watch(authenticated, (value) => {
  if (!value) {
    useProfile().profile.value = null;

    if (router.currentRoute.value.name !== "payment-return")
      void router.replace("/");
  }
});
</script>

<template>
  <div class="app-shell">
    <header class="app-header">
      <RouterLink :to="authenticated ? '/debates' : '/'" class="wordmark"
        >VibeDebate</RouterLink
      >

      <GlassPanel
        as="nav"
        inset
        v-if="authenticated"
        class="main-nav"
        aria-label="Основная навигация"
      >
        <RouterLink to="/debates">Дебаты</RouterLink
        ><RouterLink to="/profile">Профиль</RouterLink>
        <RouterLink v-if="profile?.roles?.includes('admin')" to="/admin"
          >Мониторинг</RouterLink
        >
        <AppButton v-if="free" class="usage-upgrade" @click="show"
          >Подключить Pro</AppButton
        >
      </GlassPanel>
    </header>
    <RouterView v-slot="{ Component }"
      ><Transition name="page" mode="out-in"
        ><component :is="Component" /></Transition
    ></RouterView>
    <AIRefusalDialog />
    <SubscriptionDialog v-if="owner" v-model="open" />
    <GlassPanel
      v-if="offer"
      as="aside"
      class="subscription-offer"
      aria-label="Предложение Pro"
    >
      <div class="subscription-offer-head">
        <h2>Недельный лимит исчерпан</h2>
        <button
          type="button"
          class="icon-button"
          aria-label="Скрыть предложение"
          @click="dismiss"
        >
          <X :size="18" aria-hidden="true" />
        </button>
      </div>
      <p role="status">
        Обновится {{ resetDate.format(new Date(offer.resets_at)) }}
      </p>
      <AppButton @click="show">Посмотреть Pro</AppButton>
    </GlassPanel>
  </div>
</template>
