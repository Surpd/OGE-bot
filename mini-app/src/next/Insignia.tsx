import type { ReactNode } from "react";

export type AwardFamily = "algebra" | "geometry" | "streak" | "season";

const families: Record<AwardFamily, string> = {
  algebra: "Алгебра",
  geometry: "Геометрия",
  streak: "Серия тренировок",
  season: "Сезонный кубок",
};

interface ArtProps {
  className?: string;
  decorative?: boolean;
}

function Illustration({
  children,
  className,
  decorative,
  label,
}: ArtProps & { children: ReactNode; label: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 124 112"
      role={decorative ? undefined : "img"}
      aria-label={decorative ? undefined : label}
      aria-hidden={decorative || undefined}
      fill="none"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      {children}
    </svg>
  );
}

function Algebra({ level }: { level: number }) {
  return (
    <>
      {level >= 3 && (
        <path
          d="M92 68H43Q29 68 29 55V18h61a9 9 0 0 1 9 9v35Z"
          fill="#dbb27b"
          stroke="#483225"
          strokeWidth="2"
        />
      )}
      <path
        d="M27 27h61q8 0 8 8v55H34q-7 0-7-8Z"
        fill="#d77b51"
        stroke="#483225"
        strokeWidth="2"
      />
      <path
        d="M29 27h60v53H28c-6 0-10 3-10 8V40q0-13 11-13Z"
        fill="#f3dcc0"
        stroke="#483225"
        strokeWidth="2"
      />
      <path
        d="M18 88q0-8 10-8h68q-7 0-7 10H26q-8 0-8-2Z"
        fill="#fbecce"
        stroke="#483225"
        strokeWidth="2"
      />
      <path
        d="M32 37v38m-9-5h59m-39-3h30"
        stroke="#b09a81"
        strokeWidth="1.25"
      />
      <path d="M37 45q20 63 44-1" stroke="#9d3e2d" strokeWidth="3" />
      <circle cx="48" cy="69" r="2.8" fill="#9d3e2d" />
      <circle cx="69" cy="69" r="2.8" fill="#9d3e2d" />
      {level >= 2 && (
        <path
          d="m76 63 18-33 7-4 1 9-18 33-9 7Z"
          fill="#d78442"
          stroke="#483225"
          strokeWidth="2"
        />
      )}
      {level >= 2 && (
        <path
          d="m76 63 8 5-9 7Z"
          fill="#f7e2bb"
          stroke="#483225"
          strokeWidth="2"
        />
      )}
      {level === 4 && (
        <>
          <path
            d="M53 81h17v18l-9-5-8 5Z"
            fill="#ae4432"
            stroke="#483225"
            strokeWidth="2"
          />
          <circle
            cx="61.5"
            cy="81"
            r="10"
            fill="#f1b553"
            stroke="#483225"
            strokeWidth="2"
          />
          <path d="m56 81 4 4 7-8" stroke="#74462c" strokeWidth="2" />
        </>
      )}
    </>
  );
}

function Geometry({ level }: { level: number }) {
  return (
    <>
      {level >= 3 && (
        <>
          <path
            d="M31 49a40 40 0 1 1 49 48L31 49Z"
            fill="#c6d9cd"
            stroke="#294250"
            strokeWidth="2"
          />
          <path
            d="M44 47a28 28 0 1 1 39 38M49 32l5 8m17-16v9m22 3-6 7m17 14-9 2m4 21-8-5"
            stroke="#506f6d"
            strokeWidth="2"
          />
        </>
      )}
      <path
        d="M24 89h75l-1 7H23Z"
        fill="#567f83"
        stroke="#294250"
        strokeWidth="2"
      />
      <path
        d="m24 89 17-64 58 64Zm13-9 45 0-35-38Z"
        fill="#f4d999"
        fillRule="evenodd"
        stroke="#294250"
        strokeWidth="2"
      />
      <path
        d="m24 89 8-7m4-38 6 2m-9 10 5 1m-8 10 5 2m13 14v5m13-5v5m13-5v5m13-5v5"
        stroke="#786240"
        strokeWidth="1.5"
      />
      <path d="m48 41-9 35 9 1 2-8-9-2" stroke="#786240" strokeWidth="1.5" />
      {level >= 2 && (
        <>
          <path
            d="m60 67 15-37 12 41m-10-28 4 14h-9"
            stroke="#294250"
            strokeWidth="6"
          />
          <path
            d="m60 67 15-37 12 41m-10-28 4 14h-9"
            stroke="#78a8a2"
            strokeWidth="3"
          />
          <path d="m58 69-2 7m31-5 2 7" stroke="#294250" strokeWidth="2" />
          <circle
            cx="75"
            cy="30"
            r="5"
            fill="#e1b870"
            stroke="#294250"
            strokeWidth="2"
          />
        </>
      )}
      {level === 4 && (
        <>
          <path
            d="M18 97h88l-7 9H24Z"
            fill="#4a6d75"
            stroke="#294250"
            strokeWidth="2"
          />
          <path d="M48 102h28" stroke="#f4d999" strokeWidth="2" />
        </>
      )}
    </>
  );
}

function Streak({ level }: { level: number }) {
  return (
    <>
      {level >= 3 && (
        <>
          <path
            d="M20 88C20 66 40 63 45 49s0-25 16-30c26-9 41 6 41 22"
            stroke="#58402d"
            strokeWidth="10"
          />
          <path
            d="M20 88C20 66 40 63 45 49s0-25 16-30c26-9 41 6 41 22"
            stroke="#d4aa7f"
            strokeWidth="7"
          />
          <path
            d="M20 88C20 66 40 63 45 49s0-25 16-30c26-9 41 6 41 22"
            stroke="#fff1d2"
            strokeWidth="1.5"
            strokeDasharray="3 5"
          />
        </>
      )}
      <path
        d="M36 58c0-15 12-29 28-29s29 13 29 29v4a29 29 0 0 1-57 0Z"
        fill="#8d4333"
        stroke="#483225"
        strokeWidth="2"
      />
      <circle
        cx="64"
        cy="57"
        r="27"
        fill="#eeaf73"
        stroke="#483225"
        strokeWidth="2"
      />
      <circle
        cx="64"
        cy="57"
        r="20"
        fill="#f9e3b2"
        stroke="#724430"
        strokeWidth="2"
      />
      <path
        d="M64 42v4m0 22v4M49 57h4m22 0h4m-15 0 8-8"
        stroke="#8e4d32"
        strokeWidth="2"
      />
      <circle cx="64" cy="57" r="2.7" fill="#8e4d32" />
      <path d="M61 29v-7h6v7m-8-8h10" stroke="#483225" strokeWidth="2.5" />
      {level >= 2 && (
        <path
          d="M39 76c8 5 14 9 25 9s17-2 27-9l7 14c-13 8-23 10-34 10s-21-3-31-10Z"
          fill="#a84337"
          stroke="#483225"
          strokeWidth="2"
        />
      )}
      {level >= 2 && (
        <path d="m49 87 2 5m13-2v5m13-8-2 5" stroke="#f7d68c" strokeWidth="2" />
      )}
      {level === 4 && (
        <>
          <path
            d="M23 79 9 78l6 10-4 9 16-2 9-6m56-9 17-7-2 10 9 7-17 5-8-4"
            fill="#a84337"
            stroke="#483225"
            strokeWidth="2"
          />
          <path d="m12 80 13 4m68 0 13-7" stroke="#f7d68c" strokeWidth="1.5" />
        </>
      )}
    </>
  );
}

function Season({ level }: { level: number }) {
  return (
    <>
      {level >= 2 && (
        <>
          <path
            d="M40 43H21c0 20 14 29 28 25M83 43h19c0 20-14 29-28 25"
            stroke="#5d3c27"
            strokeWidth="9"
          />
          <path
            d="M40 43H21c0 20 14 29 28 25M83 43h19c0 20-14 29-28 25"
            stroke="#e2a443"
            strokeWidth="5"
          />
        </>
      )}
      <path
        d="M55 66v13q0 7-11 10v5h35v-5q-11-3-11-10V66Z"
        fill="#bf7234"
        stroke="#5d3c27"
        strokeWidth="2"
      />
      <path
        d="M36 33h51v11q0 24-25 29-26-5-26-29Z"
        fill="#e3a243"
        stroke="#5d3c27"
        strokeWidth="2"
      />
      <path d="M42 40h20v31Q42 65 42 46Z" fill="#f4c670" />
      <path
        d="M34 32h55v9H34Z"
        fill="#f7d17f"
        stroke="#5d3c27"
        strokeWidth="2"
      />
      <path
        d="M43 89h38v10H43Z"
        fill="#edb45a"
        stroke="#5d3c27"
        strokeWidth="2"
      />
      <path d="M53 46h16m-16 0 8 7-8 7h16" stroke="#754520" strokeWidth="2" />
      {level >= 3 && (
        <>
          <path
            d="M33 95q-12-7-12-16 12 3 16 15-5-14 0-19 6 8 4 20m50 0q12-7 12-16-12 3-16 15 5-14 0-19-6 8-4 20"
            fill="#658475"
            stroke="#3b584c"
            strokeWidth="1.5"
          />
          <path
            d="M34 98h56v7H34Z"
            fill="#783f32"
            stroke="#5d3c27"
            strokeWidth="2"
          />
        </>
      )}
      {level === 4 && (
        <>
          <path
            d="M50 32V16l12 6 12-6v16Z"
            fill="#f5c46b"
            stroke="#5d3c27"
            strokeWidth="2"
          />
          <path d="M51 13h7m8 0h7" stroke="#a95737" strokeWidth="2" />
          <path d="M47 24l-7-4m37 4 7-4" stroke="#a95737" strokeWidth="2" />
          <path d="m59 25 3-3 3 3-3 3Z" fill="#a95737" />
        </>
      )}
    </>
  );
}

export function StudioAward({
  family,
  level,
  className,
  decorative,
}: ArtProps & { family: AwardFamily; level: number }) {
  const Art = {
    algebra: Algebra,
    geometry: Geometry,
    streak: Streak,
    season: Season,
  }[family];

  return (
    <Illustration
      className={className}
      decorative={decorative}
      label={families[family]}
    >
      <Art level={level} />
    </Illustration>
  );
}

const leagueNames = ["бронзовая", "серебряная", "золотая", "алмазная"];

export function LeagueInsignia({
  league,
  className,
  decorative,
}: ArtProps & { league: string }) {
  const firstWord = league.trim().toLowerCase().split(/\s+/)[0];
  const index = leagueNames.indexOf(firstWord);

  return (
    <Illustration className={className} decorative={decorative} label={league}>
      {index === 0 && (
        <g stroke="#582f29" strokeWidth="2">
          <path d="M28 34q34-30 68 0v41q-34 36-68 0Z" fill="#b9674a" />
          <path d="M33 34q29-22 58 0v37Q62 102 33 71Z" fill="#e19570" />
          <path d="M42 69V51l10-7h21l10 7v18l-21 14Z" fill="#965043" />
          <path
            d="M50 62h25M62 50v23m-10-13 7 3m9-3-3 3"
            stroke="#fbe4be"
            strokeWidth="3"
          />
          <path d="M37 41l12-6m26 0 12 6M44 79l18 11 18-11" stroke="#f9c49b" />
        </g>
      )}
      {index === 1 && (
        <g stroke="#364b5c" strokeWidth="2">
          <path
            d="m7 39 34-4-8 24 11 11H25l-9-11 10-3-11-6 10-3Z"
            fill="#a8bac3"
          />
          <path
            d="m117 39-34-4 8 24-11 11h19l9-11-10-3 11-6-10-3Z"
            fill="#a8bac3"
          />
          <path d="M30 46q0-30 32-30t32 30v28L62 99 30 74Z" fill="#cadbe0" />
          <path d="M38 47q0-21 24-21t24 21v22L62 89 38 69Z" fill="#6d8d9f" />
          <path
            d="M48 62q0-12 8-12t12 12 8 0q0 11-8 11T56 60q-5-9-8 2Z"
            fill="none"
            stroke="#f7f2e7"
            strokeWidth="3"
          />
          <path d="M48 43q12-11 28 0M36 76l26 22 26-22" stroke="#f7f2e7" />
        </g>
      )}
      {index === 2 && (
        <g stroke="#654222" strokeWidth="2">
          <path
            d="M60 86 31 94l6-11L21 80l11-6-10-7 13-4-8-10 18 2m19 31 29 8-6-11 16-3-11-6 10-7-13-4 8-10-18 2"
            fill="#dfa24d"
          />
          <path d="M35 42 47 20h30l12 22-4 38-23 14-23-14Z" fill="#e6ac58" />
          <path d="M41 43 51 27h22l10 16-5 32-16 11-16-11Z" fill="#f8d78a" />
          <path d="m50 66 12-22 12 22H50Zm5 7h14m-7-29v22" strokeWidth="2.5" />
          <path d="m37 41 10-17m30 0 10 17m-36 37 11 7 11-7" stroke="#fff0b4" />
        </g>
      )}
      {index === 3 && (
        <g stroke="#353d5a" strokeWidth="2">
          <path
            d="M62 9 101 32l11 30-20 23-30 20-30-20-20-23 11-30Z"
            fill="#878fb8"
          />
          <path d="m62 9 39 23-19 5-20-16-20 16-19-5Z" fill="#ddd7e8" />
          <path
            d="M12 62l23 3 27 40-30-20Zm100 0-23 3-27 40 30-20Z"
            fill="#a6a7c7"
          />
          <path d="M62 21 89 65 62 91 35 65Z" fill="#c3bbdd" />
          <path d="M62 21v70L35 65Z" fill="#eee7ec" />
          <path d="M50 62V48m0 14h24m-19-4 6-7 6 4 5-10" stroke="#4b537a" />
          <path d="m35 65 27 7 27-7m-7-28 19-5m-59 5-19-5" />
        </g>
      )}
      {index < 0 && (
        <path
          d="M32 35 62 22l30 13v36L62 91 32 71Z"
          fill="#eee9df"
          stroke="#756a5e"
          strokeWidth="2"
        />
      )}
    </Illustration>
  );
}
