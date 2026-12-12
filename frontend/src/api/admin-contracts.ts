export type UserStatus = "active" | "banned" | "deleted";
export type UserSort =
  "cost" | "tokens" | "suspicion" | "requests" | "chats" | "newest";
export type UsageDimension = "operation" | "model" | "provider" | "status";
export type UsageSort = "cost" | "tokens" | "requests" | "failed" | "latency";
export type Signal =
  | "hourly_burst"
  | "high_failure_rate"
  | "repeated_blocks"
  | "high_daily_tokens";
export interface DateRange {
  date_from: string;
  date_to: string;
}
export interface UserQuery extends DateRange {
  user_id?: string;
  status?: UserStatus;
  suspicious: boolean;
  sort: UserSort;
  limit: number;
  offset: number;
}
export type UsageQuery = DateRange &
  Partial<Record<UsageDimension, string>> & {
    group_by: UsageDimension;
    sort: UsageSort;
  };
export type EventQuery = DateRange &
  Partial<Record<UsageDimension, string>> & {
    user_id?: string;
    limit: number;
    offset: number;
  };
export interface ActivityTotals {
  active_users: number;
  registrations: number;
  debates: number;
  chats: number;
  messages: number;
  mastered_chats: number;
  analyses: number;
  analysis_failures: number;
}
export interface DashboardReport {
  totals: ActivityTotals;
  days: (ActivityTotals & { day: string })[];
  issues: { key: string; count: number }[];
}
export interface UsageTotals {
  requests: number;
  completed: number;
  failed: number;
  blocked: number;
  cancelled: number;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  reasoning_tokens: number;
  usage_reported: number;
  cost_usd?: string;
  p95_latency_ms: number | null;
}
export interface UsageReport {
  totals: UsageTotals;
  days: (UsageTotals & { day: string })[];
  groups: (UsageTotals & { key: string })[];
  costs: {
    currency: string;
    amount: string;
    requests: number;
    estimated: boolean;
  }[];
  options: Record<UsageDimension, string[]>;
}
export interface AdminUser {
  id: string;
  display_name: string | null;
  status: UserStatus;
  created_at: string;
  last_request_at: string | null;
  requests: number;
  tokens: number;
  cost_usd?: string;
  chats: number;
  signals: Signal[];
}
export interface UserDetails {
  user: AdminUser;
  activity: DashboardReport;
  usage: UsageReport;
  moderation: { action: string; reason: string; created_at: string }[];
}
export interface UsageEvent {
  id: string;
  user_id: string;
  created_at: string;
  operation_type: string;
  provider: string;
  model: string;
  status: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost?: string | null;
  currency?: string;
}
export interface Page<T> {
  items: T[];
  total: number;
}
