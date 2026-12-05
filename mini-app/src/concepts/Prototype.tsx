import { lazy, Suspense, useState } from "react";
import {
  BookOpen,
  House,
  Layers,
  Medal,
  Trophy,
  UserRound,
} from "lucide-react";
import { getAwardProgress, getLeague, getNewAwards } from "../rewards";
import { bank, completeSession, initialState } from "../store";
import { createSession, type SessionData } from "../session-model";
import Session from "../Session";
import {
  date,
  names,
  screens,
  type Concept,
  type ConceptProps,
  type Screen,
} from "./model";
import MoreScreens from "./MoreScreens";
const views = {
  arcade: lazy(() => import("./Arcade")),
  sport: lazy(() => import("./Sport")),
  smart: lazy(() => import("./Smart")),
};
const nav = [
  ["home", House, "Главная"],
  ["catalog", BookOpen, "Каталог"],
  ["competition", Trophy, "Лига"],
  ["awards", Medal, "Награды"],
  ["profile", UserRound, "Профиль"],
] as const;
export default function Prototype({
  concept,
  screen,
}: {
  concept: Concept;
  screen: Screen;
}) {
  const [state, setState] = useState(() => initialState(date));
  const [session, setSession] = useState(() =>
    createSession("practice", ["9-2"], "Линейное уравнение"),
  );
  const go = (s: Screen) => {
    location.hash = concept + "/" + s;
  };
  const launch = (mode: string, ids: string[], title: string) => {
    setSession(createSession(mode, ids, title));
    go("solve");
  };
  const start = (id = "9-2") => {
    const q = bank.get(id);
    if (q) launch("practice", [id], q.type);
  };
  const complete = (s: SessionData) => {
    setState((v) => {
      const next = completeSession(v, s, date);
      return { ...next, lastAwards: getNewAwards(v, next).map((a) => a.id) };
    });
    go("result");
  };
  const question = bank.get(session.ids[session.index])!;
  const finish: ConceptProps["finish"] = (
    correct,
    hinted,
    attempts,
    answer,
    selfScore,
  ) => {
    const updated: SessionData = {
      ...session,
      entries: {
        ...session.entries,
        [question.id]: {
          correct,
          hinted,
          attempts,
          answer,
          selfScore,
          outcome:
            selfScore !== undefined
              ? "self_checked"
              : correct
                ? "solved"
                : "failed",
        },
      },
    };
    if (session.index === session.ids.length - 1) complete(updated);
    else {
      setSession({ ...updated, index: session.index + 1 });
      window.scrollTo(0, 0);
    }
  };
  const props = {
    screen,
    go,
    start,
    finish,
    state,
    question,
    result: state.history[0],
    awards: getAwardProgress(state),
    league: getLeague(state, date).current,
  };
  const View = views[concept];
  return (
    <div className={"lab app-" + concept}>
      <div className="lab-strip">
        <a
          href={
            "#compare/" +
            (screens.slice(0, 6).includes(screen) ? screen : "home")
          }
        >
          <Layers size={15} /> Галерея
        </a>
        <b>{names[concept]}</b>
      </div>
      <main id="lab-main" className={"lab-content lab-content-" + screen}>
        {screen === "result" && state.lastAwards.length > 0 && (
          <aside className="lab-unlocked">
            <img src="./bop/win.webp" alt="" width="58" height="66" />
            <div>
              <small>Новая награда</small>
              <strong>
                {props.awards.find((a) => a.id === state.lastAwards[0])?.title}
              </strong>
            </div>
            <button onClick={() => go("awards")}>В коллекцию</button>
          </aside>
        )}
        {screen === "solve" && session.mode === "exam" ? (
          <Session
            session={session}
            onChange={setSession}
            onFinish={complete}
          />
        ) : screens.slice(0, 6).includes(screen) ? (
          <>
            <Suspense fallback={<p role="status">Загрузка…</p>}>
              <View
                key={
                  screen === "solve"
                    ? session.startedAt + "-" + question.id
                    : screen
                }
                {...props}
              />
            </Suspense>
          </>
        ) : (
          <MoreScreens {...props} launch={launch} />
        )}
      </main>
      {screen !== "solve" && (
        <nav className="lab-nav" aria-label="Основная навигация">
          {nav.map(([s, Icon, label]) => (
            <a
              href={"#" + concept + "/" + s}
              key={s}
              aria-current={s === screen ? "page" : undefined}
            >
              <Icon size={20} strokeWidth={1.8} />
              <span>{label}</span>
            </a>
          ))}
        </nav>
      )}
    </div>
  );
}
