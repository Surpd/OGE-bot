import { useContext, useEffect, useRef, useState } from "react";
import {
  MotionConfigContext,
  motion,
  useInView,
  useReducedMotion,
} from "motion/react";

type Beat = { pose: string; lead?: string; line?: string; id?: string };
const beats = {
  welcome: {
    pose: "coach",
    lead: "phone",
    line: "Ну что, погнали?",
    id: "BOP-120",
  },
  return: {
    pose: "coach",
    lead: "phone",
    line: "О, снова в деле.",
    id: "BOP-106",
  },
  resume: { pose: "coach", line: "Продолжаем?", id: "BOP-116" },
  start: { pose: "tablet" },
  correct: { pose: "phone", line: "Красиво.", id: "BOP-126" },
  difficulty: {
    pose: "think",
    lead: "tablet",
    line: "Так, давай ещё раз.",
    id: "BOP-153",
  },
  hint: { pose: "tablet" },
  review: { pose: "think" },
  repair: { pose: "phone", line: "А вот теперь сошлось.", id: "BOP-146" },
  mastery: { pose: "coach" },
  finish: { pose: "tablet" },
  strong: {
    pose: "win",
    lead: "phone",
    line: "Вот это я понимаю.",
    id: "BOP-006",
  },
  award: { pose: "win" },
  promotion: { pose: "win" },
} satisfies Record<string, Beat>;

export type BopEvent = keyof typeof beats;
const articulated = {
  welcome: 420,
  return: 420,
  difficulty: 520,
  strong: 360,
} as const;

function PoseSequence({ event, still }: { event: BopEvent; still: boolean }) {
  const { pose, lead, line, id }: Beat = beats[event];
  const reduced = useReducedMotion();
  const config = useContext(MotionConfigContext);
  const moving = !still && !reduced && config.reducedMotion !== "always";
  const scene = useRef<HTMLDivElement>(null);
  const visible = useInView(scene, { once: true, amount: 0.2 });
  const target = useRef<HTMLImageElement>(null);
  const [settled, setSettled] = useState(false);
  const cut = lead && moving;
  useEffect(() => {
    if (!cut || !visible) return;
    let alive = true;
    let timer: number | undefined;
    // A pose change is a cut between finished drawings. Wait for decoding to avoid a blank frame.
    const decoded = target.current?.decode();
    void Promise.resolve(decoded)
      .catch(() => {})
      .then(() => {
        if (alive)
          timer = window.setTimeout(
            () => setSettled(true),
            articulated[event as keyof typeof articulated],
          );
      });
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [cut, event, visible]);
  const final = !cut || settled;
  return (
    <div
      ref={scene}
      className="bop-beat"
      data-bop-event={event}
      data-bop-final={final}
      data-voice={id}
    >
      <div className="bop-poses" aria-hidden="true">
        {cut && !settled && (
          <img className="bop-lead" src={"./bop/" + lead + ".webp"} alt="" />
        )}
        <img
          ref={target}
          className="bop-hold"
          src={"./bop/" + pose + ".webp"}
          alt=""
          style={{ visibility: final ? "visible" : "hidden" }}
        />
      </div>
      {line && (
        <motion.span
          className="bop-line"
          initial={false}
          animate={{ opacity: final ? 1 : 0, y: final || !moving ? 0 : 3 }}
          transition={{ duration: moving ? 0.14 : 0 }}
        >
          {line}
        </motion.span>
      )}
    </div>
  );
}
export function BopBeat({
  event,
  still = false,
}: {
  event: BopEvent;
  still?: boolean;
}) {
  return <PoseSequence key={event} event={event} still={still} />;
}
export default BopBeat;
