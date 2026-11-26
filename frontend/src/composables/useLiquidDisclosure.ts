import { nextTick, ref, type Ref } from "vue";

export function useLiquidDisclosure(
  shell: Ref<HTMLElement | null>,
  header: Ref<HTMLElement | null>,
  initial: boolean,
  longContent: boolean,
) {
  const expanded = ref(initial);
  const rendered = ref(initial || longContent);
  const visible = ref(initial);
  let animation: Animation | undefined;
  let reveal: Animation[] | undefined;
  let revision = 0;
  async function setExpanded(value: boolean) {
    if (value === expanded.value) return;
    const el = shell.value;
    const trigger = header.value;
    if (!el || !trigger) return;

    const current = ++revision;
    const reducedMotion = matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    if (reveal && !reducedMotion) {
      expanded.value = value;
      visible.value = true;
      for (const effect of reveal) effect.reverse();
      return;
    }

    const from = reducedMotion ? 0 : el.offsetHeight;
    animation?.cancel();
    animation = undefined;
    for (const effect of reveal ?? []) effect.cancel();
    reveal = undefined;
    expanded.value = value;
    if (value) {
      rendered.value = true;
      visible.value = true;
    }
    if (reducedMotion) {
      visible.value = value;
      return;
    }

    await nextTick();
    if (current !== revision) return;
    const to = (value ? el : trigger).offsetHeight;
    if (Math.abs(from - to) < 1) {
      visible.value = value;
      return;
    }

    const timing: KeyframeAnimationOptions = {
      duration: value ? 440 : 280,
      easing: value
        ? "cubic-bezier(.2,1.18,.35,1)"
        : "cubic-bezier(.2,.8,.3,1)",
      fill: "both",
    };
    const distance = longContent ? el.offsetHeight - trigger.offsetHeight : 0;
    const viewport = longContent ? document.documentElement.clientHeight : 0;
    if (
      longContent &&
      distance > viewport &&
      CSS.supports("translate", "0 0") &&
      CSS.supports("clip-path", "inset(0 round 18px)")
    ) {
      const clipped = { clipPath: `inset(0 0 ${distance}px 0 round 26px)` };
      const full = { clipPath: "inset(0 round 18px)" };
      const shifted = { translate: `0 -${distance}px` };
      const placed = { translate: "0 0" };
      const followers: HTMLElement[] = [];
      // The surrounding blocks follow the reveal without relaying out each frame.
      for (
        let branch: HTMLElement | null = el;
        branch && branch.tagName !== "MAIN";
        branch = branch.parentElement
      ) {
        for (
          let sibling = branch.nextElementSibling;
          sibling;
          sibling = sibling.nextElementSibling
        ) {
          if (
            sibling instanceof HTMLElement &&
            sibling.getBoundingClientRect().top - distance < viewport
          )
            followers.push(sibling);
        }
      }
      const running = el.animate(
        value ? [clipped, full] : [full, clipped],
        timing,
      );
      const effects = [
        running,
        ...followers.map((sibling) =>
          sibling.animate(
            value ? [shifted, placed] : [placed, shifted],
            timing,
          ),
        ),
      ];
      reveal = effects;
      running.onfinish = async () => {
        const finishedRevision = revision;
        visible.value = expanded.value;
        await nextTick();
        if (reveal !== effects || finishedRevision !== revision) return;
        for (const effect of effects) effect.cancel();
        reveal = undefined;
      };
      return;
    }

    const running = el.animate(
      [{ height: `${from}px` }, { height: `${to}px` }],
      timing,
    );
    animation = running;
    running.onfinish = async () => {
      if (current !== revision) return;
      if (!value) {
        visible.value = false;
        await nextTick();
      }
      running.cancel();
      if (animation === running) animation = undefined;
    };
  }
  return {
    expanded,
    rendered,
    visible,
    setExpanded,
    dispose: () => {
      revision++;
      animation?.cancel();
      for (const effect of reveal ?? []) effect.cancel();
    },
  };
}
