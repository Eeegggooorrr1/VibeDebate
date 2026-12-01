import { environment } from "../config/environment";
import { findAIRefusal, publishAIRefusal } from "./ai-refusals";
import type { ApiErrorResponse } from "./contracts";
import { ApiError } from "./http";
import type { Challenge } from "altcha/lib";

const retryMessage =
  "Не удалось получить ответ. Попробуйте отправить аргумент ещё раз.";

const guestMessages: Record<string, string> = {
  guest_rate_limited: "Слишком много попыток. Попробуйте чуть позже.",
  guest_challenge_invalid: "Проверка устарела. Отправьте аргумент ещё раз.",
  guest_protection_unavailable: "Пробные дебаты временно недоступны.",
  guest_input_too_large:
    "Аргумент слишком длинный. Сократите его и отправьте снова.",
};

async function guestError(response: Response, signal: AbortSignal) {
  const body: ApiErrorResponse = await response.json().catch(() => ({}));
  const code = body.error?.code ?? "guest_reply_unavailable";
  if (!signal.aborted) publishAIRefusal(code);
  return new ApiError(
    response.status,
    code,
    findAIRefusal(code)?.message ?? guestMessages[code] ?? retryMessage,
  );
}

export async function fetchGuestChallenge(
  signal: AbortSignal,
): Promise<Challenge> {
  const response = await fetch(
    `${environment.apiBaseUrl}/guest/debate/challenge`,
    {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    },
  );
  if (!response.ok) throw await guestError(response, signal);
  return response.json();
}

export async function askGuestOpponent(
  question: string,
  argument: string,
  signal: AbortSignal,
  proof?: string,
): Promise<string> {
  const response = await fetch(`${environment.apiBaseUrl}/guest/debate/reply`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify({ question, argument, proof }),
    signal,
  });
  if (!response.ok) throw await guestError(response, signal);
  const result: { reply?: unknown } | null = await response
    .json()
    .catch(() => null);
  if (typeof result?.reply !== "string" || !result.reply.trim()) {
    throw new Error(retryMessage);
  }
  return result.reply;
}
