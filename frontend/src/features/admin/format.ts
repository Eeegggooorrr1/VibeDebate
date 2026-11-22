import type { DateRange, Signal, UsageTotals } from "../../api/admin-contracts";

const integer = new Intl.NumberFormat("ru-RU");
const compact = new Intl.NumberFormat("ru-RU", {
  notation: "compact",
  maximumFractionDigits: 1,
});
const day = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});
const dateTime = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

export const number = (value: number) => integer.format(value);
export const shortNumber = (value: number) => compact.format(value);
export const labelDay = (value: string) =>
  day.format(new Date(`${value}T00:00:00Z`));
export const labelTime = (value: string | null) =>
  value ? dateTime.format(new Date(value)) : "—";
export const tokens = (row: UsageTotals) =>
  row.input_tokens + row.output_tokens;
export const percent = (n: number, d: number) =>
  d
    ? `${((100 * n) / d).toLocaleString("ru-RU", { maximumFractionDigits: 1 })}%`
    : "—";
export const latency = (ms: number | null) =>
  ms === null
    ? "—"
    : `${(ms / 1000).toLocaleString("ru-RU", { maximumFractionDigits: 2 })} с`;
export const statusLabels: Record<string, string> = {
  active: "Активен",
  banned: "Заблокирован",
  deleted: "Удалён",
  failed: "Ошибка",
  blocked: "Отказ фильтра",
  cancelled: "Отменён",
  completed: "Завершён",
};
export const signalLabels: Record<Signal, string> = {
  hourly_burst: "Всплеск запросов",
  high_failure_rate: "Высокая доля ошибок",
  repeated_blocks: "Повторные отказы фильтра",
  high_daily_tokens: "Высокий суточный расход",
};
const labels: Record<string, string> = {
  opponent_reply: "Ответ оппонента",
  message_analysis: "Анализ реплики",
  context_summary: "Сжатие контекста",
  exercise_generate: "Генерация упражнения",
  exercise_feedback: "Проверка упражнения",
  attack_seed: "Тезис для атаки",
  defense_seed: "Тезис для защиты",
  debate_plan: "План дебатов",
  chat_suggestion: "Подбор темы",
  content_check: "Проверка содержания",
  suggest_attack: "Тема для атаки",
  suggest_defense: "Тема для защиты",
  unclear_claim: "Неясный тезис",
  claim_shift: "Смена тезиса",
  irrelevance: "Уход от темы",
  unsupported_inference: "Необоснованный вывод",
  contradiction: "Противоречие",
  false_dilemma: "Ложная дилемма",
  hasty_generalization: "Поспешное обобщение",
  straw_man: "Подмена аргумента",
  ad_hominem: "Переход на личности",
  circular_reasoning: "Круг в доказательстве",
  equivocation: "Подмена значения",
  causal_error: "Ошибка причинности",
  weak_evidence: "Слабое обоснование",
  unanswered_objection: "Пропущенное возражение",
  overclaiming: "Слишком сильный вывод",
  burden_shift: "Перенос бремени доказательства",
  appeal_to_authority: "Апелляция к авторитету",
};
export const labelKey = (key: string) =>
  labels[key] ?? statusLabels[key] ?? key;
export function recentDays(days: number): DateRange {
  const end = new Date();
  const start = new Date(end);
  start.setUTCDate(start.getUTCDate() - days + 1);
  return {
    date_from: start.toISOString().slice(0, 10),
    date_to: end.toISOString().slice(0, 10),
  };
}
