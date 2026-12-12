const listeners = new Set<() => void>();

export function publishUsageLimit(code?: string) {
  if (code === "usage_limit_reached")
    listeners.forEach((listener) => listener());
}

export function subscribeToUsageLimit(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
