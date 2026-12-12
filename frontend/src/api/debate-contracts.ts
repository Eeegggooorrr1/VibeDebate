export interface Debate {
  id: string;
  mode: "basic" | "advanced";
  topic_title: string;
  user_position: string;
  opponent_position: string;
  status: string;
  created_at: string;
  chats?: Chat[];
}
export interface Chat {
  scored_answers?: number;
  score_total?: number;
  good_streak?: number;
  progress?: number;
  mastered_at?: string | null;
  mastery_source?: string | null;
  id: string;
  debate_id: string;
  side: "attack" | "defense";
  title: string;
  description: string;
  seed_claim: string;
  attack_hint?: string | null;
  opponent_persona_id: string;
  difficulty: number;
  status: string;
}
export interface Message {
  reply_to_message_id?: string | null;
  reply_to_content?: string | null;
  id: string;
  chat_id: string;
  sequence_no: number;
  role: string;
  content: string;
  sources?: MessageSource[];
  generation_status: string;
  client_request_id: string | null;
}
export interface MessageSource {
  url: string;
  title: string;
  start_index?: number | null;
  end_index?: number | null;
}
export type DebateModel = "deepseek-flash" | "deepseek-v4-pro";
export interface ChatReplyOptions {
  model: DebateModel;
  web_search: boolean;
}
export interface Topic {
  id: string;
  title: string;
  description: string;
  default_positions: string[];
}
export interface Persona {
  key?: string;
  id: string;
  name: string;
  description: string;
  available_difficulties: number[];
  difficulty_labels?: Record<number, string>;
}
export interface Category {
  id: string;
  name: string;
}

export interface ChatSuggestion {
  title: string;
  description: string;
  seed_claim: string;
  hint: string | null;
}
export interface AnalysisIssue {
  type: string;
  severity: "low" | "medium" | "high";
  evidence_quote: string;
  explanation: string;
  improvement: string;
  confidence: number;
}
export interface MessageAnalysis {
  message_id: string;
  status: "pending" | "running" | "completed" | "failed";
  is_substantive: boolean | null;
  overall_score: number | null;
  confidence: number | null;
  dimensions: {
    key: string;
    score: number | null;
    applicable: boolean;
    explanation: string;
  }[];
  strengths: string[];
  conduct_flags: string[];
  issues: AnalysisIssue[];
  next_step: string | null;
}
