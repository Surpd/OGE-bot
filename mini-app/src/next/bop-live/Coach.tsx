import { useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { MotionConfigContext, useInView, useReducedMotion } from "motion/react";
import { LiveBop } from "./LiveBop";
import { lines, select, type Cue } from "./voice";
import "./coach.css";

type SceneProps = {
  identity: string;
  cue: Cue;
  location: "home" | "feedback" | "result";
  moving?: boolean;
  number?: number;
  children: ReactNode;
};

export function Coach(props: SceneProps) {
  return <Scene key={props.cue + ":" + props.identity} {...props} />;
}

function Scene({ identity, cue, location, children, moving = true, number = 0 }: SceneProps) {
  const ref = useRef<HTMLDivElement>(null);
  const visible = useInView(ref, { once: true, amount: .15 });
  const [delivery] = useState(() => select(cue, identity, number >= 15 && number <= 19));
  const reduced = useReducedMotion();
  const config = useContext(MotionConfigContext);
  const animate = moving && !delivery.repeated && !reduced && config.reducedMotion !== "always";
  useEffect(() => {
    if (visible) delivery.record();
  }, [delivery, visible]);

  const { pose } = delivery;
  const id = location === "home" && delivery.repeated ? undefined : delivery.id;
  const event = cue === "perfectFive" || cue === "strongLong" ? "strong" : cue;
  return (
    <div ref={ref} className={"bop-scene bop-" + location}
      data-bop-event={event} data-variant={delivery.variant} data-voice={id && "BOP-" + String(id).padStart(3, "0")}>
      <div className={location === "home" ? "bop-copy hybrid-training-copy" : "bop-copy"}>
        {id && <div className="bop-bubble" data-moving={animate}><strong>{lines[id]}</strong></div>}
        {children}
      </div>
      <LiveBop className={location === "home" ? "hybrid-bop" : "bop-actor"}
        pose={pose} moving={animate} variant={delivery.variant} />
    </div>
  );
}

export function CoachFeedback({ identity, cue, children, detail, action, number }: {
  identity: string; cue: Cue; number?: number; children: ReactNode; detail?: ReactNode; action?: ReactNode;
}) {
  return (
    <div className="ln-solve-pose bop-response">
      <Coach location="feedback" number={number} identity={identity} cue={cue}>
        <div className={cue === "hint" ? "bop-status ln-hint" : cue === "difficulty" ? "bop-status ln-feedback" : "bop-status"} role="status">{children}</div>
        {detail && <div className="bop-detail">{detail}</div>}
        {action}
      </Coach>
    </div>
  );
}
