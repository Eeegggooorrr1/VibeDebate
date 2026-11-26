import { onBeforeUnmount, ref } from "vue";
import { getSkills, type SkillsReport } from "../../api/skills";

export function useSkills() {
  const report = ref<SkillsReport>();
  const loading = ref(false);
  const error = ref("");
  let controller: AbortController | undefined;

  async function load() {
    controller?.abort();
    const active = new AbortController();
    controller = active;
    loading.value = true;
    error.value = "";
    try {
      const result = await getSkills(active.signal);
      if (!active.signal.aborted) report.value = result;
    } catch (reason) {
      if (!active.signal.aborted)
        error.value =
          reason instanceof Error
            ? reason.message
            : "Не удалось загрузить навыки.";
    } finally {
      if (!active.signal.aborted) loading.value = false;
    }
  }

  onBeforeUnmount(() => controller?.abort());
  return { report, loading, error, load };
}
