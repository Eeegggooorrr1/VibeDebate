import { fetchGuestChallenge } from "../../api/guest-debates";

export async function solveGuestChallenge(
  controller: AbortController,
): Promise<string> {
  const [challenge, { pbkdf2, solveChallenge }] = await Promise.all([
    fetchGuestChallenge(controller.signal),
    import("altcha/lib"),
  ]);
  controller.signal.throwIfAborted();

  const solution = await solveChallenge({
    challenge,
    deriveKey: pbkdf2.deriveKey,
    controller,
    timeout: 20_000,
  });
  if (!solution) {
    throw new Error(
      "Не удалось завершить проверку. Отправьте аргумент ещё раз.",
    );
  }
  return btoa(JSON.stringify({ challenge, solution }));
}
