import { skin } from "./skin";

export type Pose = "point" | "approve" | "support" | "trophy" | "notebook" | "think"
  | "mastery" | "wait" | "lean" | "drawing" | "map" | "sit" | "promote";
type Point = [number, number];
type Rig = {
  head: Point;
  elbow: Point;
  wrist: Point;
  eyes: [number, number, number, number][];
  armWeight: (x: number, y: number) => number;
  handWeight: (x: number, y: number) => number;
};

// Coordinates on the original illustrations in club/poses.
const rigs: Record<Pose, Rig> = {
  point: {
    head: [143, 125], elbow: [217, 171], wrist: [294, 130],
    eyes: [[150, 99, 11, 6], [175, 99, 5, 6]],
    armWeight: (x, y) => smooth(184, 251, x - .24 * (y - 155)) * smooth(285, 204, y),
    handWeight: x => smooth(275, 313, x),
  },
  approve: {
    head: [200, 125], elbow: [82, 205], wrist: [98, 167],
    eyes: [[162, 99, 6, 6], [188, 98, 11, 6]],
    armWeight: (x, y) => smooth(151, 104, x) * smooth(243, 181, y) * smooth(72, 131, y),
    handWeight: (_, y) => smooth(188, 149, y),
  },
  support: {
    head: [201, 121], elbow: [152, 183], wrist: [110, 192],
    eyes: [[166, 99, 8, 5], [194, 95, 10, 6]],
    armWeight: (x, y) => smooth(186, 121, x) * smooth(249, 198, y) * smooth(112, 154, y),
    handWeight: x => smooth(137, 89, x),
  },
  notebook: {
    head: [227, 234], elbow: [69, 410], wrist: [112, 392],
    eyes: [[178, 200, 13, 6], [229, 194, 15, 7]],
    armWeight: (x, y) => smooth(216, 179, x) * smooth(267, 322, y) * smooth(451, 405, y),
    handWeight: x => smooth(90, 137, x),
  },
  think: {
    head: [195, 141], elbow: [101, 260], wrist: [134, 180],
    eyes: [[162, 108, 9, 4], [186, 94, 10, 4]],
    armWeight: (x, y) => smooth(202, 159, x) * smooth(109, 141, y) * smooth(274, 200, y),
    handWeight: (_, y) => smooth(204, 164, y),
  },
  mastery: {
    head: [225, 146], elbow: [76, 148], wrist: [112, 78],
    eyes: [[189, 106, 8, 5], [218, 106, 12, 6]],
    armWeight: (x, y) => smooth(153, 125, x) * smooth(211, 135, y),
    handWeight: (_, y) => smooth(113, 62, y),
  },
  wait: {
    head: [237, 135], elbow: [130, 254], wrist: [118, 205],
    eyes: [[199, 101, 8, 5], [228, 98, 11, 6]],
    armWeight: (x, y) => smooth(178, 126, x) * smooth(300, 225, y) * smooth(103, 151, y),
    handWeight: (x, y) => smooth(151, 98, x) * smooth(239, 191, y),
  },
  lean: {
    head: [195, 122], elbow: [109, 167], wrist: [157, 199],
    eyes: [[163, 94, 6, 5], [187, 90, 11, 6]],
    armWeight: (x, y) => smooth(113, 162, x) * smooth(212, 187, x) * smooth(132, 175, y) * smooth(282, 244, y),
    handWeight: (_, y) => smooth(178, 212, y),
  },
  drawing: {
    // Both hands and the set square turn around the same pivot.
    head: [175, 151], elbow: [217, 220], wrist: [217, 220],
    eyes: [[148, 123, 10, 5], [183, 117, 12, 7]],
    armWeight: (x, y) => smooth(65, 110, x) * smooth(352, 319, x)
      * smooth(311, 261, y) * smooth(136, 186, y + .66 * (x - 190)),
    handWeight: () => 0,
  },
  map: {
    head: [265, 221], elbow: [87, 292], wrist: [150, 302],
    eyes: [[221, 186, 12, 6], [263, 185, 16, 7]],
    armWeight: (x, y) => smooth(68, 128, x) * smooth(246, 202, x)
      * smooth(222, 279, y) * smooth(385, 353, y),
    handWeight: x => smooth(125, 179, x),
  },
  sit: {
    head: [185, 97], elbow: [130, 117], wrist: [161, 141],
    eyes: [[173, 73, 7, 4], [191, 69, 8, 5]],
    armWeight: (x, y) => smooth(86, 126, x) * smooth(201, 168, x) * smooth(95, 119, y) * smooth(207, 165, y),
    handWeight: (_, y) => smooth(123, 152, y),
  },
  promote: {
    head: [207, 126], elbow: [145, 114], wrist: [111, 86],
    eyes: [[192, 102, 7, 4], [205, 103, 7, 4]],
    armWeight: (x, y) => smooth(176, 128, x) * smooth(160, 95, y),
    handWeight: () => 0,
  },
  trophy: {
    head: [260, 220], elbow: [93, 316], wrist: [101, 265],
    eyes: [[215, 156, 10, 10], [257, 165, 18, 12]],
    armWeight: (x, y) => smooth(212, 145, x - .2 * Math.max(0, 130 - y)) * smooth(365, 251, y),
    handWeight: (_, y) => smooth(317, 245, y),
  },
};

function smooth(a: number, b: number, t: number) {
  const x = Math.max(0, Math.min(1, (t - a) / (b - a)));
  return x * x * (3 - 2 * x);
}

function beat(t: number, start: number, peak: number, hold: number, end: number) {
  return smooth(start, peak, t) * (1 - smooth(hold, end, t));
}

// The shoulders lead, the wrist catches up and the fringe settles last.
function gesture(pose: Pose, t: number) {
  const prep = beat(t, 0, .23, .23, .44);
  const reach = beat(t, .21, .53, .78, 1.53);
  const follow = beat(t, .3, .61, .85, 1.62);
  const nod = beat(t, .26, .49, .51, .84);
  const settle = beat(t, .78, .97, .98, 1.28);
  switch (pose) {
    case "point":
      return { lean: -1.1 * prep + 1.5 * reach, tilt: 3 * prep - 4.4 * reach + settle,
        lift: 3 * prep - 2 * reach, elbow: 5 * prep - 6.8 * reach + 1.1 * settle,
        hand: 3 * prep - 3.8 * follow, extend: 4 * reach, dip: 1.6 * nod };
    case "approve":
      return { lean: 1.2 * prep - reach, tilt: 2 * prep - 4 * nod - 1.6 * settle,
        lift: 2 * prep - 3 * reach, elbow: 5 * prep - 6 * reach,
        hand: 2 * prep - 3 * follow, extend: -4 * reach, dip: 5.2 * nod + 2.4 * settle };
    case "support": {
      const offer = beat(t, .16, .79, 1.11, 2.04);
      return { lean: -1.6 * offer, tilt: -5.3 * beat(t, .04, .56, .93, 1.86),
        lift: 3.6 * offer, elbow: -2 * prep + 5.5 * offer,
        hand: 5.8 * beat(t, .31, .87, 1.14, 2.09), extend: -4 * offer, dip: 2.5 * offer };
    }
    case "notebook": {
      // Two short pencil strokes, the gaze leads the hand.
      const trace = beat(t, .21, .53, .58, .77) + .7 * beat(t, .71, .98, 1, 1.32);
      return { lean: -.9 * reach, tilt: -3.4 * reach + settle, lift: 1.5 * reach,
        elbow: -2.6 * trace, hand: -5.3 * trace, extend: 2 * trace, dip: 5 * reach };
    }
    case "think":
      return { lean: -.65 * reach, tilt: -4.8 * follow + settle, lift: 1.9 * reach,
        elbow: -1.5 * follow, hand: 2 * follow, extend: -1.6 * nod, dip: 2 * reach };
    case "mastery": {
      // Draw the fist down, drive it back up, then let the shoulders settle.
      const punch = beat(t, .14, .39, .49, .85) + .42 * beat(t, .78, .97, 1, 1.39);
      return { lean: 2 * prep - 2.4 * punch, tilt: 4 * prep - 5.3 * punch,
        lift: 4 * prep - 3 * punch, elbow: 9 * prep - 10 * punch,
        hand: -6 * prep + 8 * punch, extend: 10 * prep - 5 * punch, dip: -3 * punch };
    }
    case "wait":
      return { lean: -1.7 * reach, tilt: 2.8 * prep - 6.5 * follow,
        lift: 2 * prep - 2 * reach, elbow: -4 * prep + 10 * reach,
        hand: -6 * prep + 8 * follow - 4 * settle, extend: -4 * reach, dip: 3 * nod };
    case "lean":
      return { lean: 1.4 * follow, tilt: 6.7 * reach - 2 * settle, lift: 1.4 * prep,
        elbow: -2 * reach, hand: 9 * follow - 5 * settle, extend: 0, dip: 6 * nod };
    case "drawing":
      return { lean: .6 * prep - .8 * reach, tilt: -5.2 * follow,
        lift: 1.4 * prep, elbow: 2 * prep - 4.5 * reach, hand: 0, extend: 0, dip: 3 * nod };
    case "map": {
      const tap = beat(t, .26, .48, .53, .69) + .86 * beat(t, .63, .85, .95, 1.35);
      return { lean: -1.2 * follow, tilt: -4.6 * reach, lift: 1.5 * follow,
        elbow: -3.2 * prep + 1.6 * tap, hand: 1.5 * tap, extend: 3.8 * tap, dip: 4 * nod };
    }
    case "sit":
      return { lean: .8 * reach, tilt: -5.4 * follow, lift: 1.4 * reach,
        elbow: 2 * reach, hand: -7 * follow, extend: 0, dip: 2.4 * nod };
    case "promote":
      return { lean: -.85 * reach, tilt: 3 * follow - 2.6 * settle, lift: -1.6 * nod,
        elbow: 0, hand: 0, extend: 0, dip: -2.1 * reach };
    case "trophy":
      return { lean: -1.1 * prep + 1.4 * reach, tilt: -3 * prep + 4.8 * reach - 1.2 * settle,
        lift: 6 * prep - 8 * reach + 2 * settle, elbow: -1.5 * prep + 2.6 * reach,
        hand: .7 * follow, extend: 4 * prep - 10 * follow, dip: -3 * nod };
  }
}

// Sample in the resting pose. Every point has a single source, even
// where the sleeve bends into the shoulder.
function joint([cx, cy]: Point, degrees: number) {
  const angle = degrees * Math.PI / 180;
  const s = Math.sin(angle), c = Math.cos(angle) - 1;
  return (p: { u: number; v: number }, weight: number) => {
    const x = p.u - cx, y = p.v - cy;
    p.u += (x * c + y * s) * weight;
    p.v += (y * c - x * s) * weight;
  };
}

export function animateBop(canvas: HTMLCanvasElement, image: HTMLImageElement, pose: Pose,
  onReady: () => void, variant = 0) {
  const { draw, pixels, w, h } = skin(canvas, image);
  const rig = rigs[pose];
  const [hx, hy] = rig.head;
  const scale = pose === "trophy" ? 1.45 : pose === "notebook" || pose === "map" ? 1.35
    : pose === "sit" || pose === "promote" ? .66 : 1;
  const original = pixels.slice();
  let time = 0, previous = 0, request = 0;
  // Brief one-shot feedback near the answer; leave time to read the main illustration.
  const compact = canvas.closest(".ln-solve-pose");
  const quiet = variant === 1 && (pose === "approve" || pose === "support" || pose === "think");
  const duration = pose === "support" ? 2.09 : 1.62;
  let visible = false, first = true;

  // Fade the luminous arch into a closed lid without shrinking the visor.
  function blink([cx, cy, rx, ry]: Rig["eyes"][number], closed: number) {
    for (let y = -ry; y <= ry; y++) {
      for (let x = -rx; x <= rx; x++) {
        const i = ((cy + y) * w + cx + x) * 4;
        const mask = smooth(1.1, .66, (x / rx) ** 2 + (y / ry) ** 2) * closed;
        const lid = smooth(1.55, .28, Math.abs(y - ry * .28 + (x / rx) ** 2));
        pixels[i] = original[i] * (1 - mask) + mask * (28 + 227 * lid);
        pixels[i + 1] = original[i + 1] * (1 - mask) + mask * (10 + 147 * lid);
        pixels[i + 2] = original[i + 2] * (1 - mask) + mask * (5 + 15 * lid);
      }
    }
  }

  function paint() {
    const t = time;
    const g = gesture(pose, t);
    if (quiet) {
      // A small nod acknowledges the next answer without repeating the full arm gesture.
      g.elbow *= .23;
      g.hand *= .24;
      g.extend *= .2;
      g.lean *= .48;
      g.dip += 2.8 * beat(t, .12, .38, .44, .75);
    } else if (variant === 2) {
      g.tilt += 2.1 * beat(t, .64, .89, .93, 1.37);
      g.dip += 2 * beat(t, .76, .94, .97, 1.26);
    }
    const lag = gesture(pose, t - .095);
    const breath = Math.sin(time * 1.93) + .17 * Math.sin(time * 3.86);
    const spine = joint([w / 2, h * .79], g.lean + .42 * Math.sin(time * 1.31));
    const neck = joint(rig.head, g.tilt + .9 * Math.sin(time * 1.54));
    const arm = joint(rig.elbow, g.elbow + .48 * breath);
    const wrist = joint(rig.wrist, g.hand);
    const leg = pose === "sit" && joint([181, 226], 7 * Math.sin(5.3 * t) * beat(t, 0, .28, .65, 1.61));
    const wave = pose === "promote" ? beat(t, 0, .34, .82, 1.62) : 0;
    const hairLag = (g.tilt - lag.tilt) * .85;
    if ((pose === "approve" || pose === "lean") && !quiet) {
      blink(rig.eyes[1], beat(t, .35, .48, .6, .77));
    }
    draw(p => {
      // The cup needs headroom; other illustrations already have padding.
      p.u = pose === "trophy" ? (p.x - 11) / .95 : p.x;
      p.v = pose === "trophy" ? (p.y - 27) / .95 : p.y;
      // Keep the seat, stone and podium planted. The free leg pivots at the knee.
      if (leg) leg(p, smooth(224, 313, p.y) * smooth(49, 108, p.x) * smooth(249, 167, p.x));
      if (wave && p.y < 75) {
        const cloth = smooth(119, 222, p.x) * smooth(74, 46, p.y) * smooth(0, 15, p.y);
        p.v += 6 * wave * cloth * Math.sin(.047 * (p.x - 119) - 9 * t);
      }
      const torso = pose === "sit" ? smooth(211, 115, p.v)
        : pose === "lean" ? smooth(354, 185, p.v) * smooth(107, 210, p.u)
        : pose === "promote" ? smooth(266, 136, p.v) * smooth(118, 181, p.u) * smooth(62, 92, p.v)
        : smooth(h * .89, h * .46, p.v);
      spine(p, torso);
      p.v -= (g.lift - 1.55 * breath) * torso;
      const { u: x, v: y } = p;
      const reach = rig.armWeight(x, y);
      const head = (pose === "promote" ? smooth(64, 86, y) : 1) * smooth(hy + 40 * scale, hy - 9 * scale, y)
        * smooth(115 * scale, 68 * scale, Math.abs(x - hx)) * (1 - reach);
      if (reach) {
        const hand = rig.handWeight(x, y) * reach;
        if (pose === "point" || pose === "support" || pose === "notebook") p.u -= g.extend * hand;
        else p.v -= g.extend * hand;
        arm(p, reach);
        wrist(p, hand);
      }
      if (head) {
        neck(p, head);
        p.v -= (g.dip - .52 * breath) * head;
        const fringe = smooth(hy - 56 * scale, hy - 105 * scale, y) * head;
        p.u += fringe * hairLag;
        p.v += fringe * (g.lift - lag.lift) * .32;
      }
    });
  }

  function tick(now: number) {
    request = 0;
    const dt = previous ? Math.min((now - previous) / 1000, .06) : 0;
    if (previous && dt < 1 / 32) return schedule();
    previous = now;
    time += dt * (compact ? 1.55 : 1) * (quiet ? 1.17 : 1);
    paint();
    if (first) { first = false; onReady(); }
    schedule();
  }
  function schedule() {
    if (request || !visible || document.hidden) return;
    if (time < duration + .06) request = requestAnimationFrame(tick);
    else dispose();
  }
  function visibility() {
    cancelAnimationFrame(request);
    request = previous = 0;
    schedule();
  }
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    visibility();
  });
  observer.observe(canvas);
  document.addEventListener("visibilitychange", visibility);
  function dispose() {
    observer.disconnect();
    document.removeEventListener("visibilitychange", visibility);
    cancelAnimationFrame(request);
  }
  return dispose;
}
