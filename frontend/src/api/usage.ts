import { request } from "./http";

export type UsagePeriod = "week" | "month";

export interface UsageDay {
  day: string;
  percent: number;
}

export interface UsageReport {
  plan: "free" | "pro";
  expires_at: string | null;
  weekly_percent: number;
  limit_reached: boolean;
  resets_at: string;
  days: UsageDay[];
}

export const getUsage = (period: UsagePeriod, signal?: AbortSignal) =>
  request<UsageReport>(`/me/usage?period=${period}`, { signal });
export const activateSubscription = () =>
  request<void>("/me/subscription/demo", { method: "POST" });
export const cancelSubscription = () =>
  request<void>("/me/subscription", { method: "DELETE" });
