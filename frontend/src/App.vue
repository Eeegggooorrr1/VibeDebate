<script setup lang="ts">
import { RouterView, useRouter } from "vue-router";

import { watch } from "vue";

import { useSession } from "./auth/session";

import { useProfile } from "./features/profile/useProfile";
import { useUsage } from "./features/profile/useUsage";
import AIRefusalDialog from "./components/ui/AIRefusalDialog.vue";
import AppButton from "./components/ui/AppButton.vue";
import GlassPanel from "./components/ui/GlassPanel.vue";

const router = useRouter();

const { authenticated } = useSession();
const { profile } = useProfile();
const { free, saving, error: usageError, setOwner, change } = useUsage();

watch(
  () =>
    authenticated.value && profile.value?.onboardingCompleted
      ? profile.value.id
      : undefined,
  setOwner,
  { immediate: true },
);

watch(authenticated, (value) => {
  if (!value) {
    useProfile().profile.value = null;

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
        <AppButton
          v-if="free"
          class="usage-upgrade"
          :busy="saving"
          @click="change(true)"
          >Подключить Pro</AppButton
        >
      </GlassPanel>
    </header>
    <p
      v-if="free && usageError && router.currentRoute.value.name !== 'profile'"
      class="error-message"
      role="alert"
    >
      {{ usageError }}
    </p>

    <RouterView v-slot="{ Component }"
      ><Transition name="page" mode="out-in"
        ><component :is="Component" /></Transition
    ></RouterView>
    <AIRefusalDialog />
  </div>
</template>
