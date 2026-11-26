import { onBeforeUnmount, ref } from "vue";
import { useRouter } from "vue-router";
import {
  createBasicDebate,
  draftBasicDebates,
  type BasicDebateOption,
} from "../../api/automatic-debates";
import { failure } from "../../api/debates";

export function useAutomaticDebates(category?: string) {
  const router = useRouter();
  const options = ref<BasicDebateOption[]>([]);
  const difficulty = ref<number>();
  const loading = ref(false);
  const creating = ref("");
  const error = ref("");
  let controller: AbortController | undefined;
  let disposed = false;

  async function load() {
    if (loading.value || creating.value) return;
    const active = new AbortController();
    controller = active;
    loading.value = true;
    error.value = "";
    try {
      const result = await draftBasicDebates(
        options.value.map((option) => option.topic_id),
        active.signal,
        category,
      );
      if (!active.signal.aborted) {
        options.value = result.options;
        difficulty.value = result.difficulty;
      }
    } catch (reason) {
      if (!active.signal.aborted) error.value = failure(reason);
    } finally {
      loading.value = false;
    }
  }

  async function start(option: BasicDebateOption) {
    if (creating.value || loading.value) return;
    creating.value = option.topic_id;
    error.value = "";
    try {
      const debate = await createBasicDebate({
        topic_id: option.topic_id,
        topic_title: option.topic_title.trim(),
        user_position: option.user_position.trim(),
        opponent_position: option.opponent_position.trim(),
      });
      if (!disposed) await router.push(`/debates/${debate.id}`);
    } catch (reason) {
      if (!disposed) error.value = failure(reason);
    } finally {
      creating.value = "";
    }
  }

  onBeforeUnmount(() => {
    disposed = true;
    controller?.abort();
  });
  return { options, difficulty, loading, creating, error, load, start };
}
