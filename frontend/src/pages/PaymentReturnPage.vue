<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { ApiError } from "../api/http";
import {
  checkoutError,
  confirmationLink,
  getCheckout,
  type CheckoutStatus,
} from "../api/payments";
import { useSession } from "../auth/session";
import AppButton from "../components/ui/AppButton.vue";
import GlassPanel from "../components/ui/GlassPanel.vue";
import { useUsage } from "../features/profile/useUsage";
import "../styles/features/subscription.css";

const route = useRoute();
const { authenticated, login } = useSession();
const { load: refreshUsage } = useUsage();
const order = ref<CheckoutStatus>();
const error = ref("");
const checking = ref(false);
const paymentId = computed(() => {
  const value = route.query.payment;
  return typeof value === "string" &&
    /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(value)
    ? value
    : undefined;
});
const confirmation = computed(() =>
  confirmationLink(order.value?.confirmation_url),
);
const pending = computed(
  () => !order.value || ["created", "pending"].includes(order.value.status),
);
let controller: AbortController | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;

function stopChecking() {
  clearTimeout(timer);
  controller?.abort();
  controller = undefined;
  checking.value = false;
}

async function check(attempt = 0) {
  if (!paymentId.value || !authenticated.value || checking.value) return;
  clearTimeout(timer);
  const current = new AbortController();
  controller = current;
  checking.value = true;
  error.value = "";
  try {
    const result = await getCheckout(paymentId.value, current.signal);
    if (current.signal.aborted) return;
    order.value = result;
    if (result.status === "succeeded") void refreshUsage();
    if (result.status === "created") {
      const retryAt = result.retry_at ? Date.parse(result.retry_at) : NaN;
      const delay = Number.isFinite(retryAt)
        ? Math.min(60_000, Math.max(3000, retryAt - Date.now()))
        : 3000;
      timer = setTimeout(() => void check(), delay);
    } else if (pending.value && attempt < 3) {
      timer = setTimeout(() => void check(attempt + 1), 3000);
    }
  } catch (reason) {
    if (!current.signal.aborted) {
      error.value = checkoutError(reason);
      if (
        attempt < 3 &&
        reason instanceof ApiError &&
        (reason.status === 0 || reason.status >= 500)
      ) {
        timer = setTimeout(() => void check(attempt + 1), 3000);
      }
    }
  } finally {
    if (controller === current) checking.value = false;
  }
}

async function signIn() {
  try {
    await login(new URL(route.fullPath, location.origin));
  } catch {
    error.value = "Не удалось открыть вход. Попробуйте ещё раз.";
  }
}

watch(
  [paymentId, authenticated],
  () => {
    stopChecking();
    order.value = undefined;
    error.value = "";
    void check();
  },
  { immediate: true },
);
onBeforeUnmount(stopChecking);
</script>

<template>
  <main class="profile-page payment-return-page">
    <GlassPanel class="profile-panel payment-return">
      <h1>Оплата Pro</h1>
      <p v-if="!paymentId" class="muted">Ссылка на платёж неполная.</p>
      <p v-else-if="!authenticated" class="muted">
        Войдите в аккаунт, в котором начали оплату.
      </p>
      <p v-else-if="order?.status === 'succeeded'" role="status">
        Оплата подтверждена. Pro активирован.
      </p>
      <p v-else-if="order?.status === 'canceled'" role="status">
        Платёж отменён. Попробуйте оформить подписку снова в профиле.
      </p>
      <p v-else-if="!error" role="status" class="muted">
        {{
          order?.status === "created"
            ? "Готовим ссылку на оплату…"
            : order
              ? "Ждём подтверждения от ЮKassa."
              : "Проверяем платёж…"
        }}
      </p>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      <div class="subscription-actions">
        <AppButton v-if="paymentId && !authenticated" @click="signIn"
          >Войти</AppButton
        >
        <template v-else>
          <a
            v-if="confirmation && pending"
            :href="confirmation"
            class="app-button app-button--primary"
            >Продолжить оплату</a
          >
          <AppButton
            v-if="paymentId && authenticated && pending"
            variant="secondary"
            :busy="checking"
            @click="check()"
            >Проверить статус</AppButton
          >
          <RouterLink
            class="app-button app-button--quiet"
            :to="authenticated ? '/profile' : '/'"
          >
            {{ authenticated ? "В профиль" : "На главную" }}
          </RouterLink>
        </template>
      </div>
    </GlassPanel>
  </main>
</template>
