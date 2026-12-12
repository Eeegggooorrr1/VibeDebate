import { request } from "./http";
import type { CheckoutQuote } from "./payments";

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
  pro_weekly_budget_multiplier?: number;
  pro_checkout?: CheckoutQuote | null;
  can_cancel_demo?: boolean;
  days: UsageDay[];
}

export const getUsage = (period: UsagePeriod, signal?: AbortSignal) =>
  request<UsageReport>(`/me/usage?period=${period}`, { signal });
export const cancelDemoSubscription = () =>
  request<void>("/me/subscription", { method: "DELETE" });
