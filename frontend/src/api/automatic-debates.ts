import { request } from "./http";
import type { Debate } from "./debate-contracts";

export interface BasicDebateDraft {
  topic_id: string;
  topic_title: string;
  user_position: string;
  opponent_position: string;
}

export interface BasicDebateOption extends BasicDebateDraft {
  category: string;
}

export interface BasicDebateSuggestions {
  difficulty: number;
  options: BasicDebateOption[];
}

export function draftBasicDebates(
  excluded: string[],
  signal: AbortSignal,
  category?: string,
) {
  return request<BasicDebateSuggestions>("/debates/basic/suggestions", {
    method: "POST",
    body: JSON.stringify({
      excluded_topic_ids: excluded,
      category_id: category,
    }),
    signal,
  });
}

export function createBasicDebate(draft: BasicDebateDraft) {
  return request<Debate>("/debates/basic", {
    method: "POST",
    body: JSON.stringify(draft),
  });
}
