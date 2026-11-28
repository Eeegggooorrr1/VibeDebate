import { ApiError, request } from "./http";
import { failure } from "./debates";

export type GameTactic =
  "consequence" | "counterexample" | "alternative" | "principle";
export type GamePhase =
  | "player_argument"
  | "opponent_rebuttal"
  | "opponent_argument"
  | "player_rebuttal"
  | "judging"
  | "completed";
export type GameSide = "player" | "opponent";

export interface GameTopic {
  id: string;
  title: string;
  category: string;
  positions: [string, string];
}

export interface GameCard {
  number: number;
  tactic: GameTactic;
  title: string;
  hint: string;
}

export interface GameRound {
  number: number;
  initiator: GameSide;
  tactic: GameTactic;
  card_title: string;
  card_number: number;
  argument: string;
  rebuttal: string | null;
}

export interface GameSummary {
  id: string;
  topic_title: string;
  player_position: string;
  updated_at: string;
  completed: boolean;
}

export interface GameVerdict {
  winner: GameSide | "draw";
  deciding_round: number;
  reason: string;
  alternative: string;
}

export interface DebateGame extends GameSummary {
  opponent_position: string;
  difficulty: number;
  rematch_of: string | null;
  player_cards: GameCard[];
  rounds: GameRound[];
  phase: GamePhase;
  round_number: number;
  version: number;
  move_limit: number;
  verdict: GameVerdict | null;
}

export type NewGame = (
  | { topic_id: string; custom_topic?: never }
  | { custom_topic: string; topic_id?: never }
) & {
  position: 0 | 1;
  difficulty: number;
  request_id: string;
};

export interface GameMove {
  round_number: number;
  content: string;
  card_number: number | null;
}

const mutate = (path: string, body: unknown, signal?: AbortSignal) =>
  request<DebateGame>(path, {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });

export const gameTopics = () => request<GameTopic[]>("/games/topics");
export const recentGames = (limit: number, offset = 0) =>
  request<GameSummary[]>(`/games?limit=${limit}&offset=${offset}`);
export const createGame = (game: NewGame) => mutate("/games", game);
export const readGame = (id: string, signal?: AbortSignal) =>
  request<DebateGame>(`/games/${id}`, { signal });
export const playGameMove = (
  id: string,
  move: GameMove,
  signal?: AbortSignal,
) => mutate(`/games/${id}/move`, move, signal);
export const advanceGame = (
  id: string,
  version: number,
  signal?: AbortSignal,
) => mutate(`/games/${id}/advance`, { version }, signal);
export const rematchGame = (id: string, request_id: string) =>
  mutate(`/games/${id}/rematch`, { request_id });

export function gameFailure(error: unknown) {
  if (error instanceof ApiError) {
    if (error.code === "game_not_found") return "Партия недоступна.";
    if (error.code === "game_turn_changed")
      return "Ход уже изменился. Обновите партию.";
    if (error.code === "game_card_unavailable")
      return "Выберите карту, которую ещё не разыграли.";
    if (error.code === "game_topic_unavailable")
      return "Эта тема больше недоступна.";
    if (error.code === "game_move_too_long") return "Реплика слишком длинная.";
  }
  return failure(error);
}
