import { useId } from "react";
import { Bolt, Crown, FlagTriangleRight } from "lucide-react";

/** Enamel shield and ribbon in the V3 league and challenge palette. */
export function Emblem({
  kind = "league",
  tier = 2,
}: {
  kind?: "league" | "season" | "daily";
  tier?: number;
}) {
  const id = useId();
  const plum = kind === "season",
    daily = kind === "daily";
  const metal = [
    ["#ffe1c1", "#d6975b", "#9d6236"],
    ["#f5f8ff", "#c4d2e0", "#8797a8"],
    ["#fff4c4", "#ffc257", "#d78331"],
    ["#dcffff", "#8ed8de", "#48a9b5"],
  ][tier] ?? ["#fff4c4", "#ffc257", "#d78331"];
  const rim =
    kind === "league" && tier === 1 ? "#657283" : plum ? "#8f72af" : "#a76a2a";
  const Icon = plum ? FlagTriangleRight : daily ? Bolt : Crown;
  return (
    <svg className="emblem" aria-hidden="true" viewBox="0 0 124 118">
      <defs>
        <linearGradient id={id} x2="100%" y2="100%">
          <stop stopColor={plum ? "#fff5ff" : daily ? "#fffec7" : metal[0]} />
          <stop
            offset=".48"
            stopColor={plum ? "#bd9bfa" : daily ? "#ffd55a" : metal[1]}
          />
          <stop
            offset="1"
            stopColor={plum ? "#7557c7" : daily ? "#ffa72c" : metal[2]}
          />
        </linearGradient>
      </defs>
      <path
        d="m43 62-14 40 14-4 8 12 13-38m15-10 15 38-15-3-7 12-14-39"
        fill={plum ? "#70539c" : "#ca590f"}
        stroke={plum ? "#4c386c" : "#a44b17"}
        strokeWidth="2"
      />
      <path
        d="m62 9 37 16-3 36c-3 16-20 27-34 34-15-7-32-18-35-34l-3-36z"
        fill={`url(#${id})`}
        stroke={rim}
        strokeWidth="3"
      />
      <path
        d="m62 18 28 12-2 29c-2 12-12 21-26 29-13-7-25-16-27-29l-2-29z"
        fill="none"
        stroke={rim}
        strokeWidth="2"
      />
      <Icon
        x="43"
        y="33"
        width="38"
        height="38"
        color={rim}
        strokeWidth="2"
        fill={plum ? "#ede2ff" : metal[0]}
      />
    </svg>
  );
}
