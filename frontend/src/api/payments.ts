import { ApiError, request } from "./http";

export interface CheckoutQuote {
  value: string;
  currency: "RUB";
  duration_months: number;
  receipt_required: boolean;
}

export interface CheckoutStatus {
  id: string;
  status: "created" | "pending" | "succeeded" | "canceled";
  confirmation_url: string | null;
  retry_at?: string | null;
}

export const startCheckout = (receiptEmail?: string) =>
  request<CheckoutStatus>("/me/subscription/checkout", {
    method: "POST",
    body: JSON.stringify({ receipt_email: receiptEmail || null }),
  });

export const getCheckout = (id: string, signal?: AbortSignal) =>
  request<CheckoutStatus>(
    `/me/subscription/payments/${encodeURIComponent(id)}`,
    { signal },
  );

export function checkoutError(reason: unknown) {
  if (reason instanceof ApiError) {
    switch (reason.code) {
      case "checkout_review_required":
        return "Предыдущий платёж требует сверки. Новая оплата пока недоступна.";
      case "subscription_already_active":
        return "Подписка Pro уже активна.";
      case "payment_not_found":
        return "Платёж не найден в этом аккаунте.";
      case "payment_provider_error":
        return "ЮKassa пока не ответила. Попробуйте ещё раз.";
      case "receipt_email_required":
        return "Укажите электронную почту для чека.";
    }
    return reason.message;
  }
  return "Не удалось связаться с сервисом оплаты. Попробуйте ещё раз.";
}

export function confirmationLink(url: string | null | undefined) {
  if (!url) return;
  try {
    const parsed = new URL(url);
    if (parsed.protocol === "https:" && !parsed.username && !parsed.password)
      return parsed.href;
  } catch {
    return;
  }
}
