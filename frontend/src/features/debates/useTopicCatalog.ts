import { computed, onBeforeUnmount, ref, shallowRef } from "vue";
import { allPages, failure } from "../../api/debates";
import type { Topic } from "../../api/debate-contracts";

const normalize = (text: string) =>
  text.trim().toLocaleLowerCase("ru").replaceAll("ё", "е");

export function useTopicCatalog() {
  const category = ref("");
  const query = ref("");
  const topics = shallowRef<Topic[]>([]);
  const loading = ref(false);
  const error = ref("");
  const cache = new Map<string, Topic[]>();
  const offsets = new Map<string, number>();
  const queries = new Map<string, string>();
  let pending: AbortController | undefined;

  const filtered = computed(() => {
    const words = normalize(query.value).split(/\s+/).filter(Boolean);
    if (!words.length) return topics.value;
    return topics.value.filter((topic) => {
      const searchable = normalize(`${topic.title} ${topic.description}`);
      return words.every((word) => searchable.includes(word));
    });
  });

  async function load(id = category.value) {
    if (category.value !== id) {
      queries.set(category.value, query.value);
      query.value = queries.get(id) ?? "";
    }
    category.value = id;
    pending?.abort();
    pending = undefined;
    error.value = "";
    const cached = cache.get(id);
    topics.value = cached ?? [];
    loading.value = !cached;
    if (cached) return;

    const controller = new AbortController();
    pending = controller;
    try {
      const params = new URLSearchParams();
      if (id) params.set("category_id", id);
      const result = await allPages<Topic>(
        id ? `/topics?${params}` : "/topics",
        controller.signal,
      );
      if (!controller.signal.aborted) {
        cache.set(id, result);
        topics.value = result;
      }
    } catch (reason) {
      if (!controller.signal.aborted) error.value = failure(reason);
    } finally {
      if (pending === controller) {
        pending = undefined;
        loading.value = false;
      }
    }
  }

  function rememberOffset(element: HTMLElement) {
    offsets.set(category.value, element.scrollTop);
  }

  function restoreOffset(element?: HTMLElement) {
    if (element) element.scrollTop = offsets.get(category.value) ?? 0;
  }

  onBeforeUnmount(() => pending?.abort());
  return {
    category,
    query,
    filtered,
    loading,
    error,
    load,
    rememberOffset,
    restoreOffset,
  };
}
