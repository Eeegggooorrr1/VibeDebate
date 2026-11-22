import type { Persona } from "../../api/debate-contracts";

const icons = new Set([
  "basic",
  "socratic",
  "formal_logician",
  "empirical_skeptic",
  "manipulator",
  "simpleton",
  "kant",
  "heidegger",
]);

export function personaImage(persona?: Persona) {
  const key = persona?.key && icons.has(persona.key) ? persona.key : "basic";
  return `/personas/${key}.svg`;
}

export function difficultyLabel(persona: Persona | undefined, level: number) {
  return (
    persona?.difficulty_labels?.[level] ??
    ["Начальная", "Средняя", "Высокая"][level - 1] ??
    String(level)
  );
}

export function defaultPersonaId(personas: Persona[]) {
  return personas.find((p) => p.key === "basic")?.id ?? personas[0]?.id ?? "";
}
