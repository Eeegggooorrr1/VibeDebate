import { environment } from "../config/environment";
import { accessToken, endSession } from "../auth/session";
import type { ApiErrorResponse } from "./contracts";
import { publishAIRefusal } from "./ai-refusals";
import { publishUsageLimit } from "./usage-limits";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: ApiErrorResponse["detail"],
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = await accessToken();
  let response: Response;
  try {
    response = await fetch(`${environment.apiBaseUrl}${path}`, {
      ...options,
      headers: {
        ...options.headers,
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        Authorization: `Bearer ${token}`,
      },
    });
  } catch {
    throw new ApiError(
      0,
      "network_error",
      "Сервер недоступен. Попробуйте ещё раз.",
    );
  }
  if (!response.ok) {
    if (response.status === 401) endSession();
    const body: ApiErrorResponse = await response.json().catch(() => ({}));
    if (!options.signal?.aborted) {
      publishAIRefusal(body.error?.code);
      publishUsageLimit(body.error?.code);
    }
    const messages: Record<number, string> = {
      401: "Сессия завершена. Войдите снова.",
      403: "Доступ к аккаунту ограничен.",
      429: "Слишком много запросов. Попробуйте позже.",
      422: "Проверьте заполненные поля.",
      503: "Сервис временно недоступен. Попробуйте ещё раз.",
    };
    throw new ApiError(
      response.status,
      body.error?.code || "request_failed",
      (body.error?.code === "usage_limit_reached" && weeklyLimitMessage) ||
        messages[response.status] ||
        "Не удалось выполнить запрос. Попробуйте ещё раз.",
      body.detail,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const weeklyLimitMessage =
  "Недельный лимит исчерпан. Дата обновления и смена тарифа доступны в профиле.";
