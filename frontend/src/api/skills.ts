import { request } from "./http";

export interface SkillDimension {
  key: string;
  score: number | null;
  change: number | null;
  answers: number;
}

export interface TopicSkill {
  category_id: string;
  name: string;
  state: "strong" | "practice" | "insufficient";
  interested: boolean;
  answers: number;
  debates: number;
  can_train: boolean;
}

export interface SkillsReport {
  period_days: number;
  dimensions: SkillDimension[];
  categories: TopicSkill[];
}

export const getSkills = (signal: AbortSignal) =>
  request<SkillsReport>("/me/skills", { signal });
