<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Check } from "@lucide/vue";
import AppButton from "../../components/ui/AppButton.vue";
import GlassDialog from "../../components/ui/GlassDialog.vue";
import { useUsage } from "./useUsage";
import {
  checkoutError,
  confirmationLink,
  startCheckout,
} from "../../api/payments";
import "../../styles/features/subscription.css";

const open = defineModel<boolean>({ required: true });
const { report, error, load } = useUsage();
const router = useRouter();
const openingCheckout = ref(false);
const paymentError = ref("");
const receiptEmail = ref("");
const numbers = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
const rubles = new Intl.NumberFormat("ru-RU", {
  style: "currency",
  currency: "RUB",
});
const date = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
});
const multiplier = computed(() => report.value?.pro_weekly_budget_multiplier);
const quote = computed(() => report.value?.pro_checkout);
watch(open, (value) => {
  if (!value) {
    receiptEmail.value = "";
    paymentError.value = "";
  }
});

async function pay() {
  if (!quote.value || openingCheckout.value) return;
  openingCheckout.value = true;
  paymentError.value = "";
  try {
    const order = await startCheckout(receiptEmail.value.trim());
    const url = confirmationLink(order.confirmation_url);
    if (order.status === "pending" && url) window.location.assign(url);
    else {
      open.value = false;
      await router.push({
        name: "payment-return",
        query: { payment: order.id },
      });
    }
  } catch (reason) {
    paymentError.value = checkoutError(reason);
  } finally {
    openingCheckout.value = false;
  }
}
</script>

<template>
  <GlassDialog v-model="open" title="Тарифы VibeDebate" :busy="openingCheckout">
    <div class="subscription-plans">
      <section class="subscription-plan" aria-label="Тариф Free">
        <h3>Free</h3>
        <p>Базовый недельный лимит</p>
        <ul>
          <li><Check aria-hidden="true" :size="16" /> Все режимы дебатов</li>
          <li>
            <Check aria-hidden="true" :size="16" /> Анализ аргументов и
            упражнения
          </li>
        </ul>
        <span v-if="report?.plan === 'free'" class="subscription-current"
          >Ваш тариф</span
        >
      </section>
      <section
        class="subscription-plan subscription-plan--pro"
        aria-label="Тариф Pro"
      >
        <h3>Pro</h3>
        <p v-if="multiplier && multiplier > 1">
          В {{ numbers.format(multiplier) }} раз больше недельный лимит
        </p>
        <p v-else>Расширенный недельный лимит</p>
        <ul>
          <li><Check aria-hidden="true" :size="16" /> Все возможности Free</li>
          <li>
            <Check aria-hidden="true" :size="16" /> Больше ходов, анализов и
            упражнений в неделю
          </li>
        </ul>
        <span v-if="report?.plan === 'pro'" class="subscription-current">
          {{
            report.expires_at
              ? `Ваш тариф до ${date.format(new Date(report.expires_at))}`
              : "Ваш тариф"
          }}
        </span>
      </section>
    </div>
    <p v-if="error" role="alert" class="error-message">
      {{ error }}
      <button v-if="!report" type="button" class="text-action" @click="load()">
        Обновить тарифы
      </button>
    </p>
    <form
      v-if="report?.plan === 'free' && quote"
      class="subscription-checkout"
      @submit.prevent="pay"
    >
      <label v-if="quote.receipt_required" class="subscription-receipt">
        Почта для чека
        <input
          v-model="receiptEmail"
          class="text-input"
          type="email"
          autocomplete="email"
          maxlength="254"
          required
        />
      </label>
      <p v-if="paymentError" role="alert" class="error-message">
        {{ paymentError }}
      </p>
      <div class="subscription-actions">
        <AppButton type="submit" :busy="openingCheckout">
          Оплатить {{ rubles.format(Number(quote.value)) }}
        </AppButton>
        <small>
          {{
            quote.duration_months === 1
              ? "Доступ на месяц"
              : `Доступ на ${quote.duration_months} мес.`
          }}. Тестовая оплата через ЮKassa
        </small>
      </div>
    </form>
    <p
      v-else-if="report?.plan === 'free'"
      class="subscription-unavailable muted"
    >
      Оплата пока недоступна.
    </p>
  </GlassDialog>
</template>
