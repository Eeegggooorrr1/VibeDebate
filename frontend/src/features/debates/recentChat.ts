interface RecentChat {
  debateId: string;
  chatId: string;
}

const key = (owner: string) => `vibedebate:recent-chat:${owner}`;

export function readRecentChat(owner?: string): RecentChat | undefined {
  if (!owner) return;
  try {
    const stored = JSON.parse(localStorage.getItem(key(owner)) ?? "null");
    if (
      typeof stored?.debateId === "string" &&
      typeof stored?.chatId === "string"
    )
      return stored;
  } catch {
    return;
  }
}

export function rememberRecentChat(
  owner: string | undefined,
  recent: RecentChat,
) {
  if (!owner) return;
  try {
    localStorage.setItem(key(owner), JSON.stringify(recent));
  } catch {
    return;
  }
}
