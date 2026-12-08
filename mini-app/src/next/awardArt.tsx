import { ClubMedal, type ArtFamily } from "./ClubGallery";
import { useId, type ReactNode } from "react";
import type { AwardProgress, Rarity } from "../rewards";
import { StudioAward, type AwardFamily } from "./Insignia";

const palette: Record<Rarity, { light: string; mid: string; dark: string }> = {
  common: { light: "#f6c98a", mid: "#c98b50", dark: "#78482d" },
  rare: { light: "#a6c6d6", mid: "#638ea3", dark: "#36596e" },
  epic: { light: "#d2b7e5", mid: "#9470af", dark: "#5b4077" },
  legendary: { light: "#f3d37e", mid: "#c58a38", dark: "#7d4a20" },
  secret: { light: "#d8d6d0", mid: "#96938e", dark: "#55534f" },
};
const metricSeries = [
  { key: "runs", kind: "trail", targets: [1, 5, 15, 30, 75] },
  { key: "independent", kind: "arrow", targets: [1, 5, 15, 30, 50] },
  { key: "perfect", kind: "caliper", targets: [1, 3, 10, 20, 40] },
  { key: "xp", kind: "prism", targets: [50, 200, 500, 1000, 2500] },
  { key: "streak", kind: "flame", targets: [2, 3, 7, 14, 30] },
  { key: "daily", kind: "sunrise", targets: [1, 3, 7, 15, 30] },
  { key: "dailyPerfect", kind: "sun", targets: [1, 3, 7, 15, 30] },
  { key: "season", kind: "branch", targets: [1, 3, 7, 15, 30] },
  { key: "breadth", kind: "bridge", targets: [3, 6, 10, 15, 19] },
] as const;

function TopicObject({ n, step }: { n: number; step: number }) {
  const joins = step >= 1;
  const full = step >= 2;
  if (step >= 4)
    return (
      <g>
        <path d="m23 88 32-11 42 8-31 13Z" fill="#e9c888" />
        <path d="m23 88 43 10v6L23 94Z" fill="#b78c4e" />
        <path d="m66 98 31-13v6l-31 13Z" fill="#85623c" />
        <g transform="translate(2,-3) scale(.97)">
          <TopicObject n={n} step={2} />
        </g>
      </g>
    );
  switch (n) {
    case 1:
      return (
        <g>
          <path d="M30 74 42 39l40 6-12 36Z" fill="#d89049" />
          <path d="m42 39 15-12 39 7-14 11Z" fill="#f2bd6d" />
          <path d="M82 45 96 34v35L70 81Z" fill="#99552f" />
          <path
            d="m36 63 42 6M43 43l-8 22M84 48l-8 24"
            stroke="#fff0c8"
            strokeWidth="2"
          />
          {joins && (
            <path
              d="m39 58 44-5m-38 15 38-5"
              stroke="#6e563c"
              strokeWidth="1.5"
            />
          )}
          {full && (
            <path
              d="m89 24 6 8 10-1"
              fill="none"
              stroke="#eb812e"
              strokeWidth="4"
              strokeLinecap="round"
            />
          )}
        </g>
      );
    case 2:
      return (
        <g>
          <path
            d="M21 76q12-43 28 0t29 0 26 0"
            fill="none"
            stroke="#6c8590"
            strokeWidth="8"
          />
          <path d="M20 78h86M24 70h78" stroke="#f2bd6d" strokeWidth="3" />
          <path
            d="M28 75 40 51l14 24m25 0 14-24 13 24"
            fill="none"
            stroke="#ad6434"
            strokeWidth="3"
          />
          {joins && (
            <path
              d="M25 42h74M31 36v12m61-12v12"
              stroke="#d89049"
              strokeWidth="3"
            />
          )}
          {full && <path d="m51 68 9-12 9 12" fill="#f3d37e" />}
        </g>
      );
    case 3:
      return (
        <g>
          <path
            d="M62 23a31 31 0 1 0 0 62 31 31 0 0 0 0-62Zm0 10a21 21 0 1 1 0 42 21 21 0 0 1 0-42Z"
            fill="#bd7437"
            fillRule="evenodd"
          />
          <path
            d="m62 24 9 5-7 6-2 0Zm29 31-5 9-7-7 0-2ZM50 83l-9-5 7-7 2 0Z"
            fill="#f1bd6c"
          />
          <path
            d="M62 32v18l15 11"
            fill="none"
            stroke="#fff0c8"
            strokeWidth="3"
            strokeLinecap="round"
          />
          {joins && (
            <path
              d="M28 29 18 18m76 73 10 10"
              stroke="#638ea3"
              strokeWidth="3"
            />
          )}
          {full && <path d="m62 24 4 9-4 4-4-4Z" fill="#fff0c8" />}
        </g>
      );
    case 4:
      return (
        <g>
          <path d="M29 79V41l31-18 31 18v38L60 97Z" fill="#cf8b45" />
          <path d="m60 23 31 18-31 18-31-18Z" fill="#f4c778" />
          <path d="M60 59v38L29 79V41Z" fill="#a95d32" />
          <path d="m91 41-31 18v38l31-18Z" fill="#d98c42" />
          <path
            d="m60 23 31 18M60 59v38"
            fill="none"
            stroke="#fff0c8"
            strokeWidth="2"
          />
          {joins && (
            <path
              d="m44 32 31 18m-46 6 31 18"
              stroke="#f8dda0"
              strokeWidth="2"
            />
          )}
          {full && <path d="m60 11 4 8-4 7-4-7Z" fill="#fff0c8" />}
        </g>
      );
    case 5:
      return (
        <g>
          <path
            d="m59 24 15 24-14 17 10 22-10 9-5-26 10-18-15-17Z"
            fill="#d87c37"
          />
          <path
            d="m59 24 7 28-10 18 4 26-9-7 5-24-11-18 14-23Z"
            fill="#f2c56f"
          />
          <path
            d="M30 76q10-14 20-2m24-29q9-15 19-1"
            fill="none"
            stroke="#9b4d2d"
            strokeWidth="5"
            strokeLinecap="round"
          />
          {joins && (
            <path
              d="M23 45q9-14 18 0m47 38q9-14 18 0"
              fill="none"
              stroke="#eaa14e"
              strokeWidth="4"
              strokeLinecap="round"
            />
          )}
          {full && <path d="m59 12 4 10-4 7-4-7Z" fill="#fff0c8" />}
        </g>
      );
    case 6:
      return (
        <g>
          <path
            d="M34 79V39m13 40V29m13 50V48m13 31V36m13 43V25"
            stroke="#a56437"
            strokeWidth="4"
            strokeLinecap="round"
          />
          <circle cx="34" cy="37" r="8" fill="#f0c77b" />
          <circle cx="47" cy="27" r="8" fill="#d8843e" />
          <circle cx="60" cy="46" r="8" fill="#7796a1" />
          <circle cx="73" cy="34" r="8" fill="#e2aa5e" />
          <circle cx="86" cy="23" r="8" fill="#b180b7" />
          {joins && <path d="M25 88h70" stroke="#92704e" strokeWidth="3" />}
          {full && <path d="M26 18 96 18" stroke="#e7b45d" strokeWidth="2" />}
        </g>
      );
    case 7:
      return (
        <g>
          <path d="M20 65h88" stroke="#718b95" strokeWidth="4" />
          <path d="m20 65 9-6v12Zm88 0-9-6v12Z" fill="#dba255" />
          <path
            d="M34 58v14m9-14v14m9-14v14m9-26v38m9-26v14m9-14v14m9-14v14m9-14v14"
            stroke="#8a6a4b"
            strokeWidth="2"
          />
          <circle
            cx="61"
            cy="52"
            r="5"
            fill="#f4d184"
            stroke="#ad5630"
            strokeWidth="2"
          />
          {joins && (
            <path
              d="M30 82h62"
              stroke="#6c8993"
              strokeWidth="2"
              strokeDasharray="4 5"
            />
          )}
          {full && (
            <path
              d="m93 55 11 10-11 10"
              fill="none"
              stroke="#e5b55f"
              strokeWidth="3"
            />
          )}
        </g>
      );
    case 8:
      return (
        <g>
          <path d="m62 21 31 57H31Z" fill="#b78b59" />
          <path d="m62 21 1 57H31Z" fill="#f1cc7d" />
          <path d="m62 21 18 34H62Z" fill="#fff0c0" />
          <path d="m31 78 31-13 31 13Z" fill="#75503b" />
          <path d="M39 68h10m27 0h10" stroke="#d89a4e" strokeWidth="3" />
          {joins && (
            <path d="M42 40 34 32m48 8 8-8" stroke="#7c9aab" strokeWidth="3" />
          )}
          {full && (
            <path
              d="M62 12v13m-5-7 5-6 5 6"
              fill="none"
              stroke="#f3c66e"
              strokeWidth="3"
            />
          )}
        </g>
      );
    case 9:
      return (
        <g>
          <path
            d="M26 38h72M62 23v55M44 78h36M53 88h18"
            stroke="#a66338"
            strokeWidth="4"
            strokeLinecap="round"
          />
          <path d="m35 39-12 22h25Zm54 0L77 61h25Z" fill="#e6b35f" />
          <path
            d="m23 61 12 8 13-8m29 0 12 8 13-8"
            fill="none"
            stroke="#f5d58b"
            strokeWidth="2"
          />
          {joins && <path d="M39 30h46" stroke="#6f8e98" strokeWidth="3" />}
          {full && <circle cx="62" cy="22" r="5" fill="#edc676" />}
        </g>
      );
    case 10:
      return (
        <g>
          <path d="m62 25 32 54H31Z" fill="#7596a4" />
          <path d="m62 25 1 54H31Z" fill="#d9e3dd" />
          <path d="m62 25 32 54H63Z" fill="#4e7180" />
          <circle cx="53" cy="56" r="2.5" fill="#fff0c8" />
          <circle cx="68" cy="46" r="2.5" fill="#fff0c8" />
          <circle cx="75" cy="65" r="2.5" fill="#fff0c8" />
          <circle cx="53" cy="72" r="2.5" fill="#fff0c8" />
          {joins && <path d="M40 84h45" stroke="#d5a25c" strokeWidth="3" />}
          {full && <path d="m101 33 4 8-4 8-4-8Z" fill="#e6ad58" />}
        </g>
      );
    case 11:
      return (
        <g>
          <path
            d="M24 81V30m0 51h79"
            fill="none"
            stroke="#496f80"
            strokeWidth="4"
          />
          <path
            d="M35 72q13-34 25-16t21-19 17-9"
            fill="none"
            stroke="#cf7d3b"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="m90 28 9-3-2 10"
            fill="none"
            stroke="#cf7d3b"
            strokeWidth="3"
          />
          <circle cx="35" cy="72" r="4" fill="#f0c66f" />
          <circle cx="60" cy="56" r="4" fill="#f0c66f" />
          <circle cx="81" cy="37" r="4" fill="#f0c66f" />
          <circle cx="98" cy="28" r="4" fill="#f0c66f" />
          {joins && (
            <path
              d="M24 54h79M50 30v51"
              stroke="#6c8c96"
              strokeWidth="1.5"
              strokeDasharray="3 4"
            />
          )}
          {full && (
            <path d="M20 25h10M99 77v9" stroke="#dda959" strokeWidth="3" />
          )}
        </g>
      );
    case 12:
      return (
        <g>
          <path
            d="M28 34q17-9 34 3v51q-17-12-34-3Zm34 3q17-12 34-3v51q-17-6-34 3Z"
            fill="#d69a50"
          />
          <path
            d="M28 34q17-9 34 3v14q-17-12-34-3Zm34 3q17-12 34-3v14q-17-9-34 3Z"
            fill="#f3ce7b"
          />
          <path
            d="m39 55 8-7 8 7m-16 10h14m13-10 8-7 8 7m-16 10h14"
            fill="none"
            stroke="#825637"
            strokeWidth="2.5"
          />
          {joins && (
            <path
              d="m39 74 8-7 8 7m13 0 8-7 8 7"
              fill="none"
              stroke="#688894"
              strokeWidth="2"
            />
          )}
          {full && <path d="M62 36v52" stroke="#f8e5b0" strokeWidth="2" />}
        </g>
      );
    case 13:
      return (
        <g>
          <path
            d="M25 79h78M34 79V51m30 28V37m30 42V23"
            stroke="#9c6039"
            strokeWidth="5"
          />
          <path
            d="M25 51h18l-9-10Zm30-14h18L64 27Zm30-14h18l-9-10Z"
            fill="#e8b764"
          />
          <path d="M24 31h30m18 0h32" stroke="#678795" strokeWidth="3" />
          <circle
            cx="54"
            cy="31"
            r="4"
            fill="#fff0c8"
            stroke="#678795"
            strokeWidth="2"
          />
          {joins && <path d="M26 91h75" stroke="#d28a43" strokeWidth="3" />}
          {full && (
            <path
              d="m24 25 7 6-7 6"
              fill="none"
              stroke="#d28a43"
              strokeWidth="3"
            />
          )}
        </g>
      );
    case 14:
      return (
        <g>
          <path d="M22 78h22V64h19V50h18V36h21v42Z" fill="#d08a45" />
          <path
            d="M22 78h22V64H22Zm22-14h19V50H44Zm19-14h18V36H63Zm18-14h21v42H81Z"
            fill="#efc477"
          />
          <path d="M22 78h80" stroke="#8f5935" strokeWidth="4" />
          {joins && (
            <path
              d="m27 59 9-9 9 9m11-10 9-9 9 9"
              fill="none"
              stroke="#6c8c9a"
              strokeWidth="2"
            />
          )}
          {full && <circle cx="94" cy="23" r="5" fill="#e7aa56" />}
        </g>
      );
    case 15:
      return (
        <g>
          <path d="m62 20 38 66H24Z" fill="#d39852" />
          <path d="m62 20 2 66H24Z" fill="#e9b96a" />
          <path d="m62 20 21 38-21 2Z" fill="#f1cf82" />
          <path
            d="M39 60h46M48 43h28M57 27h10"
            stroke="#8f5d3d"
            strokeWidth="2"
          />
          <path d="M62 20v66" stroke="#fff0c8" strokeWidth="2" />
          {joins && <path d="m39 60 23 26" stroke="#608899" strokeWidth="2" />}
          {full && <circle cx="62" cy="20" r="4" fill="#fff0c8" />}
        </g>
      );
    case 16:
      return (
        <g>
          <path
            d="M28 63a34 34 0 0 1 68 0"
            fill="none"
            stroke="#4f7787"
            strokeWidth="7"
          />
          <path
            d="M38 63a24 24 0 0 1 48 0"
            fill="none"
            stroke="#e0a552"
            strokeWidth="4"
          />
          <path
            d="M28 63h68M62 29v34m-24-24 24 24m24-24L62 63"
            stroke="#f1c877"
            strokeWidth="2"
          />
          <path d="m62 45 5 18-5 8-5-8Z" fill="#b85c33" />
          {joins && <path d="M25 74h74" stroke="#8d5a39" strokeWidth="3" />}
          {full && <circle cx="62" cy="63" r="4" fill="#fff0c8" />}
        </g>
      );
    case 17:
      return (
        <g>
          <path d="m27 37 54-13 18 39-54 21Z" fill="#d2944d" />
          <path d="m27 37 18 39 54-13-18-39Z" fill="#efc674" />
          <path
            d="M27 37v28l18 11V76m54-13v-28"
            fill="none"
            stroke="#8d5734"
            strokeWidth="3"
          />
          <path
            d="m27 37 54-13m-36 52 54-13"
            fill="none"
            stroke="#fff0c8"
            strokeWidth="2"
          />
          {joins && (
            <path
              d="M36 40v31m16-35v30m16-34v30m16-34v30"
              stroke="#aa7243"
              strokeWidth="1.5"
            />
          )}
          {full && (
            <path
              d="m25 30 7-5 7 5"
              fill="none"
              stroke="#f2c778"
              strokeWidth="3"
            />
          )}
        </g>
      );
    case 18:
      return (
        <g>
          <path d="M27 25h67v61H27Z" fill="#93aeb3" />
          <path d="M27 25h33v61H27Z" fill="#e4c078" />
          <path
            d="M40 25v61m14-61v61m13-61v61m14-61v61m13-61v61M27 37h67M27 49h67M27 61h67M27 73h67"
            stroke="#416d7d"
            strokeWidth="1.6"
          />
          <path
            d="m34 68 15-15 13 7 21-23"
            fill="none"
            stroke="#ab592e"
            strokeWidth="4"
            strokeLinejoin="round"
          />
          {joins && <circle cx="83" cy="37" r="4" fill="#f7e2a0" />}
          {full && (
            <path
              d="m34 68 15-15 13 7 21-23"
              fill="none"
              stroke="#fff0c8"
              strokeWidth="1.3"
            />
          )}
        </g>
      );
    case 19:
      return (
        <g>
          <path d="m30 73 18-42h29l18 42-32 19Z" fill="#91aeb4" />
          <path d="m48 31 29 0 18 42H63Z" fill="#d9e0d6" />
          <path d="M30 73h65L63 92Z" fill="#4c7480" />
          <path
            d="m48 31 15 42m14-42L63 73M30 73l33-18 32 18"
            fill="none"
            stroke="#f1c674"
            strokeWidth="2.5"
          />
          <path d="m63 24 4 7-4 7-4-7Z" fill="#fff0c8" />
          {joins && <path d="M40 49h45" stroke="#fff0c8" strokeWidth="2" />}
          {full && <circle cx="63" cy="55" r="4" fill="#db8e40" />}
        </g>
      );
  }
  return null;
}

function MetricObject({ kind, step }: { kind: string; step: number }) {
  const lights = Array.from({ length: step + 1 }, (_, i) => i);
  switch (kind) {
    case "trail":
      return (
        <g>
          <path
            d="M20 76q14-5 27-27 12-19 26-1t29-21"
            fill="none"
            stroke="#845432"
            strokeWidth={3 + step}
          />
          <path
            d="M20 76q14-5 27-27 12-19 26-1t29-21"
            fill="none"
            stroke="#f3cf83"
            strokeWidth="2"
            strokeDasharray="5 5"
          />
          {lights.map((i) => (
            <path
              key={i}
              d={`M${27 + i * 15} ${76 - i * 9}l8-5v12l-8 5Z`}
              fill={i % 2 ? "#a95831" : "#e5a84c"}
              stroke="#713f2c"
              strokeWidth="1.5"
            />
          ))}
        </g>
      );
    case "arrow":
      return (
        <g>
          <path
            d="m18 68 52-43 8 11 19 1-13 14 3 13-19-9-38 29Z"
            fill="#e0a14d"
          />
          <path d="m18 68 52-43 4 20-37 33Z" fill="#f4cf7a" />
          <path d="m74 45 10 6-3 4-13-6Z" fill="#9b542e" />
          {lights.slice(0, step).map((i) => (
            <path
              key={i}
              d={`M${41 + i * 10} ${65 - i * 8}l4-3 3 4-4 3Z`}
              fill="#fff0c8"
            />
          ))}
          <path d="M30 85h56" stroke="#557783" strokeWidth="3" />
        </g>
      );
    case "caliper":
      return (
        <g>
          <path
            d="M32 23v63m56-63v63M31 40h29m-28 0 18 24m38-24H59m28 0L68 64"
            stroke="#a96536"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="M28 23h10m45 0h10M56 64h12m-12 12h12m-12-24h12"
            stroke="#edc276"
            strokeWidth="4"
          />
          {lights.slice(0, step + 1).map((i) => (
            <circle key={i} cx={43 + i * 7} cy="91" r="2.5" fill="#e4ad55" />
          ))}
        </g>
      );
    case "prism":
      return (
        <g>
          {lights.map((i) => (
            <g key={i} transform={`translate(${i * 11 - step * 4} ${-i * 8})`}>
              <path d="m30 67 19-36 21 36-20 23Z" fill="#d18a42" />
              <path d="m49 31 9 36H30Z" fill="#f4d184" />
              <path d="m58 67 12-36 16 37-16 22Z" fill="#97512e" />
              <path d="m70 31 16 37-28-1Z" fill="#e6aa54" />
            </g>
          ))}
        </g>
      );
    case "flame":
      return (
        <g>
          {lights.slice(0, Math.min(5, step + 2)).map((i) => (
            <g
              key={i}
              transform={`translate(${i * 10 - step * 4} 0) scale(${1 - i * 0.08})`}
            >
              <path
                d="M48 89q-20-17-2-42-2 14 8 15 11-16 3-37 30 26 11 48 1 12-20 16Z"
                fill={i % 2 ? "#d26b32" : "#efaa4b"}
              />
              <path d="M54 82q-8-11 2-23 11 10 3 22Z" fill="#fff0c0" />
            </g>
          ))}
        </g>
      );
    case "sunrise":
      return (
        <g>
          <path
            d="M25 72a37 37 0 0 1 74 0"
            fill="none"
            stroke="#ac6334"
            strokeWidth="7"
          />
          <path d="M22 74h81" stroke="#608392" strokeWidth="4" />
          {lights.map((i) => (
            <path
              key={i}
              d={`M${33 + i * 12} ${56 - (i % 2) * 8}l-3-8`}
              stroke="#efbd64"
              strokeWidth="3"
              strokeLinecap="round"
            />
          ))}
          <path d="M45 73a17 17 0 0 1 34 0" fill="#e9a84e" />
        </g>
      );
    case "sun":
      return (
        <g>
          <path
            d="M61 21v19m0 29v19M23 55h20m35 0h20M34 28l14 15m26 26 14 15m0-56L74 43M48 67 34 82"
            stroke="#bc7535"
            strokeWidth="6"
            strokeLinecap="round"
          />
          <path d="M62 38 79 55 62 72 45 55Z" fill="#edbd63" />
          <path d="m62 38 0 34L45 55Z" fill="#fff0c0" />
          {lights.slice(0, step).map((i) => (
            <circle key={i} cx={62 + i * 6} cy="55" r="2" fill="#9a542d" />
          ))}
        </g>
      );
    case "branch":
      return (
        <g>
          <path
            d="M61 94V24m0 27L37 33m24 33 25-27m-25 46-22-10"
            fill="none"
            stroke="#815435"
            strokeWidth="5"
            strokeLinecap="round"
          />
          {lights.map((i) => (
            <path
              key={i}
              d={`M${37 + i * 12} ${31 + (i % 3) * 16}q-11-10-3-18 12 2 9 13l-6 5Z`}
              fill={i % 2 ? "#9c7e4c" : "#d8a24e"}
              stroke="#795338"
              strokeWidth="1.5"
            />
          ))}
          <path d="M50 94h23" stroke="#bd8750" strokeWidth="4" />
        </g>
      );
    case "bridge":
      return (
        <g>
          <path
            d="M19 65h88M22 65q21-39 43 0 22-39 43 0"
            fill="none"
            stroke="#b96e3c"
            strokeWidth="5"
          />
          <path
            d="M21 65v23m43-23v23m43-23v23M25 75h78m-73 8h69"
            fill="none"
            stroke="#e4b565"
            strokeWidth="3"
          />
          {lights.map((i) => (
            <circle
              key={i}
              cx={28 + i * 14}
              cy={58 - (i % 2) * 4}
              r="3"
              fill="#f6dea1"
            />
          ))}
          <path d="M15 90h96" stroke="#637e85" strokeWidth="3" />
        </g>
      );
  }
  return null;
}

function SeasonalObject({ id }: { id: number }) {
  switch (id) {
    case 1:
      return (
        <g>
          <path
            d="m62 18 7 15 16-8-7 17 17 7-17 8 7 17-16-8-7 17-7-17-16 8 7-17-17-8 17-7-7-17 16 8Z"
            fill="#a8d0d5"
          />
          <path d="m62 18 0 76m-31-40h62" stroke="#e9f4e7" strokeWidth="3" />
          <path d="m49 51 13-16 13 16-13 20Z" fill="#719cab" />
          <path d="m62 35 13 16H62Z" fill="#e5f0e2" />
        </g>
      );
    case 2:
      return (
        <g>
          <path d="M34 25v66m0-56 49-9-17 22 17 19-49-9" fill="#e6a84f" />
          <path d="M34 35 83 26 66 48 34 48Z" fill="#f4ce79" />
          <path d="M29 91h57M51 91V68h24v23" fill="#b96c37" />
          <path
            d="m52 58 11-10 11 10"
            fill="none"
            stroke="#fff0c8"
            strokeWidth="3"
          />
        </g>
      );
    case 3:
      return (
        <g>
          <path d="M39 34q-3 28 21 35 24-7 21-35Z" fill="#d38b49" />
          <path d="M39 34q21 13 42 0" fill="#f2c573" />
          <path d="M60 68v24m-19 0h38" stroke="#9c5b35" strokeWidth="5" />
          <path
            d="M60 41q-2-18 12-23 7 13-7 22m-5 5q-5-15-19-15 1 17 18 19"
            fill="#7d9a64"
          />
          <path d="m60 46 12-25" stroke="#44674a" strokeWidth="3" />
        </g>
      );
    case 4:
      return (
        <g>
          <path
            d="m60 20 8 20 21-8-12 19 17 13-23 1-4 24-12-20-19 13 6-22-21-10 23-5 1-23 15 18Z"
            fill="#d8873c"
          />
          <path d="m60 20 8 20-8 17-8-17Z" fill="#f4c86e" />
          <path d="m60 57 34 7-23 1-4 24Z" fill="#a64f2e" />
          <circle cx="60" cy="57" r="7" fill="#fff0c3" />
          <path d="M50 94h20" stroke="#8f5735" strokeWidth="4" />
        </g>
      );
    case 5:
      return (
        <g>
          <path d="M43 24h34v20q0 17-17 22-17-5-17-22Z" fill="#d4934d" />
          <path d="M43 24h34v10H43Z" fill="#f3cb76" />
          <path d="M60 66v25m-19 0h38" stroke="#8a5534" strokeWidth="5" />
          <path d="m60 31 4 11-4 11-4-11Z" fill="#fff0c8" />
          <path d="M39 42h7m30 0h7" stroke="#7393a1" strokeWidth="3" />
        </g>
      );
    case 6:
      return (
        <g>
          <path d="M37 33q-1 28 23 35 24-7 23-35Z" fill="#cf7e3d" />
          <path d="M37 33q23 13 46 0" fill="#f3c76d" />
          <path d="M60 68v23m-18 0h36" stroke="#885436" strokeWidth="5" />
          <circle cx="60" cy="24" r="10" fill="#f2cb6f" />
          <path
            d="M60 8v-6m-15 16-5-5m35 5 5-5"
            stroke="#efb653"
            strokeWidth="4"
            strokeLinecap="round"
          />
          <path d="m60 16 3 8-3 8-3-8Z" fill="#fff2bd" />
        </g>
      );
    case 7:
      return (
        <g>
          <path
            d="M27 55h66M30 55q30-42 61 0"
            fill="none"
            stroke="#c2753a"
            strokeWidth="8"
          />
          <path
            d="M32 57v27m56-27v27M35 69h50m-45 8h40"
            stroke="#e6b35f"
            strokeWidth="4"
          />
          <path d="M42 48 60 27l18 21" fill="#f0c775" />
          <path d="m60 27 18 21H60Z" fill="#aa5930" />
          <path
            d="M45 91V72h30v19M41 93h38"
            fill="#b76c38"
            stroke="#845330"
            strokeWidth="4"
          />
        </g>
      );
    case 8:
      return (
        <g>
          <path
            d="m60 15 16 27 22 7-17 17-3 25-18-13-18 13-3-25-17-17 22-7Z"
            fill="#d49a4e"
          />
          <path d="m60 15 1 45-19 38-3-25-17-17 22-7Z" fill="#f4d17c" />
          <path d="m61 60 37-11-17 17-3 25Z" fill="#96512f" />
          <path d="M48 95h26" stroke="#8b5936" strokeWidth="5" />
          <circle cx="60" cy="15" r="5" fill="#fff0c8" />
        </g>
      );
    case 9:
      return (
        <g>
          <path d="M62 21q31 17 8 49-19 24-38 8-5-35 30-57Z" fill="#ce7138" />
          <path d="M62 21q-5 32-30 57-5-35 30-57Z" fill="#eba24f" />
          <path d="M63 25 44 78" stroke="#f6d080" strokeWidth="3" />
          <path d="M61 78v15m-17 0h34" stroke="#8f5735" strokeWidth="5" />
          <path
            d="M70 36q16-10 22 5m-39 6q-17-2-22 12"
            fill="none"
            stroke="#d99a4e"
            strokeWidth="3"
          />
        </g>
      );
    case 10:
      return (
        <g>
          <path
            d="M34 27v55m53-55v55M33 42h27m-26 0 17 24M87 42H60m26 0L69 66"
            stroke="#b56b38"
            strokeWidth="5"
            strokeLinecap="round"
          />
          <path
            d="M54 66h14m-7 0v23m-18 0h36"
            stroke="#e7b563"
            strokeWidth="5"
          />
          <path d="M29 23h11m41 0h12" stroke="#f4d48a" strokeWidth="5" />
        </g>
      );
    case 11:
      return (
        <g>
          <path
            d="m44 30 16 15 16-15 14 17-14 14 14 17-16 12-14-17-16 17-15-12 15-17-15-14Z"
            fill="#bc7940"
          />
          <path d="m44 30 16 15 16-15 6 8-22 17-22-17Z" fill="#f0c475" />
          <path d="m60 52 16 26-16 12V52Z" fill="#8a5033" />
          <path d="M42 95h36" stroke="#8a5033" strokeWidth="4" />
        </g>
      );
    case 12:
      return (
        <g>
          <path d="M40 25h40v17q0 20-20 27-20-7-20-27Z" fill="#b76d39" />
          <path d="M40 25h40v12H40Z" fill="#efc575" />
          <path d="M60 69v22m-20 0h40" stroke="#895332" strokeWidth="5" />
          <path
            d="M49 32 60 43l11-11M60 43v14"
            fill="none"
            stroke="#e5eef0"
            strokeWidth="4"
          />
          <path
            d="M34 26 29 18m61 8 5-8"
            stroke="#9ebfc7"
            strokeWidth="4"
            strokeLinecap="round"
          />
          <path
            d="M40 54q20 13 40 0"
            fill="none"
            stroke="#f3d48a"
            strokeWidth="3"
          />
        </g>
      );
    default:
      return null;
  }
}
function SecretSilhouette() {
  return (
    <g>
      <ellipse cx="62" cy="92" rx="25" ry="5" fill="#aaa7a0" opacity=".26" />
      <path
        d="m62 18 21 13 12 24-9 26-24 11-24-11-9-26 12-24Z"
        fill="#aaa7a0"
      />
      <path d="m62 18 21 13-3 31-18 19Z" fill="#c8c5bd" />
      <path d="m62 18-24 13-9 24 9 2 24-7Z" fill="#96938d" />
      <path d="m62 81 24-19-9 19-15 11Z" fill="#77756f" />
      <path d="m52 53 10-10 10 10-3 14-7 6-7-6Z" fill="#e1dfd9" />
      <path d="m62 43 10 10-3 14-7 6Z" fill="#c5c2ba" />
    </g>
  );
}

function SecretObject({ id }: { id: string }) {
  switch (id) {
    case "secret-return-1":
      return (
        <g>
          <path
            d="M62 88q-27-13-15-38 7-14 3-27 21 15 15 31 12-10 12-24 26 26 4 51-8 9-19 7Z"
            fill="#d68440"
          />
          <path d="M61 84q-14-12-5-26 7 11 15-3 10 18-3 29Z" fill="#f1cd79" />
          <path d="m61 50 1 36" stroke="#fff0c1" strokeWidth="3" />
        </g>
      );
    case "secret-modes-1":
      return (
        <g>
          <path
            d="M30 35q0-12 13-12h14v9H43v11h17v9H43q-13 0-13-12Zm64 0q0-12-13-12H67v9h14v11H64v9h17q13 0 13-12Z"
            fill="#7597a2"
          />
          <path
            d="M42 60q0-12 13-12h14v9H55v11h17v9H55q-13 0-13-12Z"
            fill="#d4974c"
          />
          <path
            d="M55 25h14m-14 34h14m-14 19h14"
            stroke="#fff0c3"
            strokeWidth="3"
          />
        </g>
      );
    case "secret-range-1":
      return (
        <g>
          <path
            d="M20 70h85M23 70q20-38 40 0 21-38 40 0"
            fill="none"
            stroke="#d08a45"
            strokeWidth="6"
          />
          <path
            d="M29 70v20m68-20v20M34 79h58m-51 8h44"
            stroke="#718f99"
            strokeWidth="3"
          />
          <path
            d="m21 58 8-7 8 7m60 0 8-7 8 7"
            fill="none"
            stroke="#f3d084"
            strokeWidth="3"
          />
          <circle cx="28" cy="47" r="4" fill="#f3d084" />
          <circle cx="98" cy="47" r="4" fill="#f3d084" />
        </g>
      );
    case "secret-season-1":
      return (
        <g>
          <path
            d="M62 91V29m0 29L39 37m23 34 25-32m-25 41L42 68"
            fill="none"
            stroke="#815435"
            strokeWidth="5"
          />
          <path
            d="M39 37q-11-18 4-24 16 6 6 23Zm48-3q7-17 20-10 0 17-17 18Zm-45 34q-16-5-14 10 14 9 23-5Z"
            fill="#d39349"
          />
          <path
            d="M62 35q0-20 1-28m-15 9 6 7m21 9 11-8"
            stroke="#fff0c0"
            strokeWidth="3"
          />
        </g>
      );
    default:
      return <SecretSilhouette />;
  }
}

const studioAwardGroups: { family: AwardFamily; ids: readonly string[] }[] = [
  {
    family: "algebra",
    ids: ["topic11-1", "topic11-2", "topic11-3", "topicSpaced11-3"],
  },
  {
    family: "geometry",
    ids: ["topic15-1", "topic15-2", "topic15-3", "topicSpaced15-3"],
  },
  { family: "streak", ids: ["streak-2", "streak-3", "streak-7", "streak-14"] },
];

export function AwardArt({ award }: { award: AwardProgress }) {
  const instance = useId().replace(/[^a-z0-9]/gi, "");
  const group = award.id.split("-")[0];
  const art: Record<string, ArtFamily> = {
    runs: "math", independent: "independent", streak: "streak", xp: "math",
    season: "season", perfect: "exam", daily: "challenge", dailyPerfect: "challenge",
    breadth: "math",
  };
  const tiers=metricSeries.find(series=>series.key===group)?.targets;
  if(art[group] && tiers)return <ClubMedal family={art[group]} tier={1+tiers.findIndex(n=>n===award.target)} title={award.title}/>;
  if(/^topic(11|15)-/.test(award.id)||/^topicSpaced(11|15)-/.test(award.id))return <ClubMedal family="math" tier={group.includes("Spaced")?4:Number(award.id.split("-")[1])} title={award.title}/>;
  for (const { family, ids } of studioAwardGroups) {
    const level = ids.indexOf(award.id) + 1;
    if (level > 0) {
      return (
        <StudioAward
          family={family}
          level={level}
          className="nx-aw-art"
          decorative
        />
      );
    }
  }
  if (award.id === "cup12-150") {
    return (
      <StudioAward family="season" level={4} className="nx-aw-art" decorative />
    );
  }
  const secretHidden = award.rarity === "secret" && !award.earned;
  const colors = palette[award.rarity];
  const metric = award.id.slice(0, award.id.lastIndexOf("-"));
  const series = metricSeries.find((item) => item.key === metric);
  const tierValue = Number(award.id.slice(award.id.lastIndexOf("-") + 1));
  const step = series
    ? Math.max(
        0,
        series.targets.findIndex((target) => Number(target) === tierValue),
      )
    : 0;
  const topic = award.id.match(/^topic(\d+)-(\d+)$/);
  const masterTopic = award.id.match(/^topicSpaced(\d+)-3$/);
  const cup = award.id.match(/^cup(\d+)-150$/);
  const id = instance + "-" + award.id.replace(/[^a-z0-9]/gi, "-");
  let object: ReactNode;
  if (secretHidden) object = <SecretSilhouette />;
  else if (award.rarity === "secret") object = <SecretObject id={award.id} />;
  else if (cup) object = <SeasonalObject id={Number(cup[1])} />;
  else if (topic || masterTopic)
    object = (
      <TopicObject
        n={Number((topic ?? masterTopic)![1])}
        step={masterTopic ? 4 : Number(topic![2]) - 1}
      />
    );
  else if (series) object = <MetricObject kind={series.kind} step={step} />;
  else object = <TopicObject n={19} step={0} />;
  return (
    <svg
      className={`nx-aw-art ${secretHidden ? "is-secret" : ""}`}
      viewBox="0 0 124 112"
      role="img"
      aria-label={
        secretHidden
          ? "Силуэт закрытой секретной награды"
          : `${award.title}: ${award.rarity} награда`
      }
    >
      <defs>
        <linearGradient id={`light-${id}`} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor={colors.light} />
          <stop offset="1" stopColor={colors.mid} />
        </linearGradient>
        <linearGradient id={`shade-${id}`} x1="0" y1="0" x2=".8" y2="1">
          <stop stopColor={colors.mid} />
          <stop offset="1" stopColor={colors.dark} />
        </linearGradient>
      </defs>
      {!secretHidden && (
        <ellipse cx="62" cy="96" rx="37" ry="5" fill="#554434" opacity=".16" />
      )}
      <g
        fill={`url(#light-${id})`}
        stroke={colors.dark}
        strokeWidth="1.8"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        {object}
      </g>
    </svg>
  );
}
