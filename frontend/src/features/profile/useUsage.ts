import { computed, ref, shallowRef } from "vue";
import {
  activateSubscription,
  cancelSubscription,
  getUsage,
  type UsagePeriod,
  type UsageReport,
} from "../../api/usage";

const report = shallowRef<UsageReport>();
const period = ref<UsagePeriod>("week");
const loading = ref(false);
const saving = ref(false);
const error = ref("");
let owner: string | undefined;
let pending: AbortController | undefined;

async function load(nextPeriod = period.value) {
  if (!owner) return;
  pending?.abort();
  const current = new AbortController();
  pending = current;
  loading.value = true;
  error.value = "";
  period.value = nextPeriod;
  try {
    const value = await getUsage(nextPeriod, current.signal);
    if (!current.signal.aborted) report.value = value;
  } catch (reason) {
    if (!current.signal.aborted)
      error.value =
        reason instanceof Error
          ? reason.message
          : "Не удалось загрузить расход.";
  } finally {
    if (pending === current) {
      pending = undefined;
      loading.value = false;
    }
  }
}

function setOwner(userId?: string) {
  if (owner === userId) return;
  pending?.abort();
  pending = undefined;
  owner = userId;
  report.value = undefined;
  error.value = "";
  period.value = "week";
  loading.value = false;
  saving.value = false;
  if (owner) void load();
}

async function change(activate: boolean) {
  if (!owner || saving.value) return;
  const userId = owner;
  saving.value = true;
  error.value = "";
  try {
    if (activate) await activateSubscription();
    else await cancelSubscription();
    if (owner === userId) await load();
  } catch (reason) {
    if (owner === userId)
      error.value =
        reason instanceof Error ? reason.message : "Не удалось изменить тариф.";
  } finally {
    if (owner === userId) saving.value = false;
  }
}

export function useUsage() {
  return {
    report,
    period,
    loading,
    saving,
    error,
    load,
    setOwner,
    change,
    free: computed(() => report.value?.plan === "free"),
  };
}
