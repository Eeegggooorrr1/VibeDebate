import { request } from "./http";
import type {
  AdminUser,
  DateRange,
  DashboardReport,
  EventQuery,
  Page,
  UsageEvent,
  UsageQuery,
  UsageReport,
  UserDetails,
  UserQuery,
} from "./admin-contracts";

function queryString(query: object) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  return params.toString();
}

export const getAdminDashboard = (period: DateRange) =>
  request<DashboardReport>(`/admin/dashboard?${queryString(period)}`);
export const getAdminUsage = (query: UsageQuery) =>
  request<UsageReport>(`/admin/usage?${queryString(query)}`);
export const getAdminUsers = (query: UserQuery) =>
  request<Page<AdminUser>>(`/admin/users?${queryString(query)}`);
export const getAdminEvents = (query: EventQuery) =>
  request<Page<UsageEvent>>(`/admin/events?${queryString(query)}`);
export const getAdminUser = (id: string, period: DateRange) =>
  request<UserDetails>(
    `/admin/users/${encodeURIComponent(id)}?${queryString(period)}`,
  );
export const moderateAdminUser = (
  id: string,
  action: "ban" | "unban",
  reason: string,
) =>
  request<void>(`/admin/users/${encodeURIComponent(id)}/${action}`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
