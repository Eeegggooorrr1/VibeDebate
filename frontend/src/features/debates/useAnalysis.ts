import { computed, onBeforeUnmount, ref, watch, type Ref } from "vue";
import {
  post,
  failure,
  fetchAnalyses,
  watchAnalysisEvents,
} from "../../api/debates";
import { ApiError } from "../../api/http";
import type { Message, MessageAnalysis } from "../../api/debate-contracts";

export function useAnalysis(
  messages: Ref<Message[]>,
  chatId: () => string | undefined,
  onCompleted?: () => void,
) {
  const results = ref<Record<string, MessageAnalysis>>({});
  const selectedId = ref("");
  const error = ref("");
  const open = ref(false);
  let lifetime: AbortController | undefined;
  let reconnect: ReturnType<typeof setTimeout> | undefined;
  const versions = new Map<string, number>();
  let sequence = 0;
  const selected = computed(() => results.value[selectedId.value]);
  const selectedMessage = computed(() =>
    messages.value.find((m) => m.id === selectedId.value),
  );

  async function refresh(messageId?: string, fresh = false) {
    const signal = lifetime?.signal;
    const targets = messages.value
      .filter(
        (m) =>
          m.role === "user" &&
          (messageId
            ? m.id === messageId
            : results.value[m.id]?.status !== "completed" &&
              (fresh || results.value[m.id]?.status !== "failed")),
      )
      .map((m) => m.id);
    const id = chatId();
    if (!signal || !id || !targets.length) return;
    const run = ++sequence;
    for (const target of targets) versions.set(target, run);
    try {
      const batch = await fetchAnalyses(id, targets, signal, fresh);
      if (signal.aborted) return;
      let completed = false;
      for (const result of batch) {
        if (versions.get(result.message_id) !== run) continue;
        completed ||=
          result.status === "completed" &&
          results.value[result.message_id]?.status !== "completed";
        results.value[result.message_id] = result;
      }
      if (completed) onCompleted?.();
      error.value = "";
    } catch (e) {
      if (
        !signal.aborted &&
        targets.some((target) => versions.get(target) === run)
      )
        error.value = failure(e);
    }
  }

  async function listen(id: string, signal: AbortSignal, attempt = 0) {
    try {
      await watchAnalysisEvents(
        id,
        signal,
        () => {
          attempt = 0;
          void refresh(undefined, true);
        },
        (messageId) => void refresh(messageId, true),
      );
    } catch (e) {
      if (e instanceof ApiError && [401, 403, 404].includes(e.status)) return;
    }
    if (!signal.aborted)
      reconnect = setTimeout(
        () => void listen(id, signal, attempt + 1),
        Math.min(30000, 1000 * 2 ** attempt),
      );
  }

  async function retry() {
    const id = selectedId.value;
    const signal = lifetime?.signal;
    const run = ++sequence;
    versions.set(id, run);
    try {
      const result = await post<MessageAnalysis>(
        `/messages/${id}/analysis/retry`,
        {},
      );
      if (signal?.aborted) return;
      if (versions.get(id) === run) results.value[id] = result;
      error.value = "";
      void refresh(id, true);
    } catch (e) {
      if (!signal?.aborted) error.value = failure(e);
    }
  }
  function inspect(id: string) {
    selectedId.value = id;
    open.value = true;
  }
  watch(
    chatId,
    (id) => {
      lifetime?.abort();
      clearTimeout(reconnect);
      versions.clear();
      results.value = {};
      selectedId.value = "";
      open.value = false;
      error.value = "";
      lifetime = id ? new AbortController() : undefined;
      if (id && lifetime) void listen(id, lifetime.signal);
    },
    { immediate: true },
  );
  watch(
    () => messages.value.map((m) => m.id).join(","),
    () => {
      const users = messages.value.filter((m) => m.role === "user");
      selectedId.value = users.at(-1)?.id || "";
      void refresh();
    },
  );
  onBeforeUnmount(() => {
    lifetime?.abort();
    clearTimeout(reconnect);
  });
  return {
    results,
    selectedId,
    selected,
    selectedMessage,
    error,
    open,
    inspect,
    retry,
    refresh,
  };
}
