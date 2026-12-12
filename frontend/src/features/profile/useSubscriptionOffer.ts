import {
  computed,
  onMounted,
  onUnmounted,
  ref,
  watch,
  type InjectionKey,
  type Ref,
} from "vue";
import { subscribeToUsageLimit } from "../../api/usage-limits";
import { useUsage } from "./useUsage";

export const openSubscriptionKey: InjectionKey<() => void> =
  Symbol("openSubscription");

export function useSubscriptionOffer(owner: Ref<string | undefined>) {
  const { report, loading, load } = useUsage();
  const open = ref(false);
  const dismissed = ref("");
  const storageKey = computed(() =>
    owner.value ? `vibedebate:pro-offer:${owner.value}` : "",
  );

  watch(
    storageKey,
    (key) => {
      open.value = false;
      try {
        dismissed.value = key ? (localStorage.getItem(key) ?? "") : "";
      } catch {
        dismissed.value = "";
      }
    },
    { immediate: true },
  );

  const offer = computed(() => {
    const usage = report.value;
    return !open.value &&
      usage?.plan === "free" &&
      usage.limit_reached &&
      usage.resets_at !== dismissed.value
      ? usage
      : undefined;
  });

  function dismiss() {
    if (!report.value) return;
    dismissed.value = report.value.resets_at;
    try {
      if (storageKey.value)
        localStorage.setItem(storageKey.value, dismissed.value);
    } catch {
      return;
    }
  }

  function show() {
    if (offer.value) dismiss();
    open.value = true;
  }

  let unsubscribe: (() => void) | undefined;
  onMounted(() => {
    unsubscribe = subscribeToUsageLimit(() => {
      if (!loading.value) void load();
    });
  });
  onUnmounted(() => unsubscribe?.());

  return { open, offer, dismiss, show };
}
