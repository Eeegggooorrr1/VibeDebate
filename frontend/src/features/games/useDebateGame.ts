import { computed, onBeforeUnmount, ref, shallowRef, watch } from "vue";
import { ApiError } from "../../api/http";
import {
  advanceGame,
  gameFailure,
  playGameMove,
  readGame,
  type DebateGame,
  type GameMove,
  type GamePhase,
} from "../../api/debate-games";

const automaticPhases: GamePhase[] = [
  "opponent_argument",
  "opponent_rebuttal",
  "judging",
];

export function useDebateGame(id: () => string) {
  const game = shallowRef<DebateGame>();
  const error = ref("");
  const loading = ref(false);
  const playing = ref(false);
  const thinking = ref(false);
  const acknowledgedRound = ref(0);
  const reviewRound = computed(() => {
    const current = game.value;
    const last = current?.rounds.at(-1);
    if (
      !current ||
      current.completed ||
      !last?.rebuttal ||
      last.number <= acknowledgedRound.value ||
      (current.phase !== "judging" && last.number >= current.round_number)
    )
      return undefined;
    return last;
  });
  const automatic = computed(
    () => !!game.value && automaticPhases.includes(game.value.phase),
  );
  let controller = new AbortController();

  async function continueGame() {
    if (!game.value || thinking.value) return;
    const signal = controller.signal;
    thinking.value = true;
    error.value = "";
    try {
      while (!signal.aborted && automatic.value && game.value) {
        const snapshot = game.value;
        try {
          const result = await advanceGame(
            snapshot.id,
            snapshot.version,
            signal,
          );
          if (signal.aborted) return;
          game.value = result;
          return;
        } catch (reason) {
          if (!(reason instanceof ApiError && reason.code === "game_busy"))
            throw reason;
          await new Promise((resolve) => setTimeout(resolve, 1600));
        }
      }
    } catch (reason) {
      if (!signal.aborted) error.value = gameFailure(reason);
    } finally {
      if (!signal.aborted) thinking.value = false;
    }
  }

  async function load() {
    controller.abort();
    controller = new AbortController();
    const signal = controller.signal;
    game.value = undefined;
    acknowledgedRound.value = 0;
    playing.value = thinking.value = false;
    loading.value = true;
    error.value = "";
    try {
      const result = await readGame(id(), signal);
      if (!signal.aborted) {
        game.value = result;
        if (result.phase === "opponent_rebuttal") void continueGame();
      }
    } catch (reason) {
      if (!signal.aborted) error.value = gameFailure(reason);
    } finally {
      if (!signal.aborted) loading.value = false;
    }
  }

  async function submit(move: GameMove) {
    if (!game.value || playing.value) return false;
    const signal = controller.signal;
    playing.value = true;
    error.value = "";
    try {
      const result = await playGameMove(game.value.id, move, signal);
      if (signal.aborted) return false;
      game.value = result;
      if (result.phase === "opponent_rebuttal") void continueGame();
      return true;
    } catch (reason) {
      if (!signal.aborted) error.value = gameFailure(reason);
      return false;
    } finally {
      if (!signal.aborted) playing.value = false;
    }
  }

  function nextRound() {
    if (!reviewRound.value || thinking.value) return;
    if (automatic.value) {
      void continueGame();
    } else {
      acknowledgedRound.value = reviewRound.value.number;
    }
  }

  watch(id, load, { immediate: true });
  onBeforeUnmount(() => controller.abort());
  return {
    game,
    error,
    loading,
    playing,
    thinking,
    automatic,
    reviewRound,
    load,
    submit,
    continueGame,
    nextRound,
  };
}
