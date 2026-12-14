import { useEffect, useRef, useState } from "react";
import type { Pose } from "./animate";
import "./live.css";

export function LiveBop({ pose, className = "", moving = true, variant = 0 }: {
  pose: Pose; className?: string; moving?: boolean; variant?: number;
}) {
  const image = useRef<HTMLImageElement>(null);
  const surface = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const canvas = surface.current, source = image.current;
    if (!moving || !canvas || !source || !("IntersectionObserver" in window)) return;
    let active = true;
    let stop: (() => void) | undefined;
    Promise.all([import("./animate"), source.decode()]).then(([{ animateBop }]) => {
      if (active) stop = animateBop(canvas, source, pose, () => setReady(true), variant);
    }).catch(() => { /* The same illustration remains visible without motion. */ });
    return () => {
      active = false;
      stop?.();
    };
  }, [moving, pose, variant]);
  return (
    <span className={"live-bop " + className} aria-hidden="true" data-pose={pose}>
      <img ref={image} alt="" draggable={false} src={"./club/poses/" + pose + ".webp"}
        style={{ visibility: ready && moving ? "hidden" : "visible" }} />
      <canvas ref={surface} style={{ visibility: ready && moving ? "visible" : "hidden" }} />
    </span>
  );
}
