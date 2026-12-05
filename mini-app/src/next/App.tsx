import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  AnimatePresence,
  MotionConfig,
  motion,
  useReducedMotion,
} from "framer-motion";
import { ArrowLeft, BookOpen, House, Trophy, UserRound } from "lucide-react";
import {
  bank,
  completeSession,
  derive,
  localDay,
  mockRepository,
  type AppState,
  type Preferences,
} from "../store";
import { createSession, type SessionData } from "../session-model";
import { getAwardProgress, getNewAwards } from "../rewards";
import { telegram } from "../telegram";
import { nextScreens, titles, type NextScreen, type Launch } from "./model";
import { Tabbar } from "./vendor/Tabbar";
import { Action, Sheet, haptic } from "./controls";
import Today from "./Today";
const Catalog = lazy(() =>
  import("./Learning").then((m) => ({ default: m.Catalog })),
);
const Solve = lazy(() =>
  import("./Learning").then((m) => ({ default: m.Solve })),
);
const Result = lazy(() =>
  import("./Learning").then((m) => ({ default: m.Result })),
);
const Exams = lazy(() =>
  import("./Learning").then((m) => ({ default: m.Exams })),
);
const Arena = lazy(() => import("./Arena").then((m) => ({ default: m.Arena })));
const Awards = lazy(() =>
  import("./Awards").then((m) => ({ default: m.Awards })),
);
const Reveal = lazy(() =>
  import("./Awards").then((m) => ({ default: m.AwardReveal })),
);
const Profile = lazy(() => import("./Profile"));
const repo = mockRepository({
  getItem: () => localStorage.getItem("bop.next.training.v1"),
  setItem: (_key, value) => localStorage.setItem("bop.next.training.v1", value),
});
function getRoute(): NextScreen {
  const value = location.hash.slice(1) as NextScreen;
  return nextScreens.includes(value) ? value : "home";
}
function readPins() {
  try {
    const ids: unknown = JSON.parse(
      localStorage.getItem("bop.next.favorites") ?? "[]",
    );
    return Array.isArray(ids)
      ? ids.filter((id): id is string => typeof id === "string").slice(0, 3)
      : [];
  } catch {
    return [];
  }
}
const tabs = [
  ["home", "Сегодня", House],
  ["catalog", "Задачи", BookOpen],
  ["league", "Арена", Trophy],
  ["profile", "Профиль", UserRound],
] as const;
function section(screen: NextScreen) {
  if (["season", "daily"].includes(screen)) return "league";
  if (["awards", "progress"].includes(screen)) return "profile";
  if (["exam", "result"].includes(screen)) return "catalog";
  return screen;
}
export default function App() {
  const [state, setState] = useState<AppState>(() => repo.load()),
    [screen, setScreen] = useState(getRoute),
    [favorites, setFavorites] = useState<string[]>(readPins);
  const [pending, setPending] = useState<SessionData | null>(null),
    [unlocks, setUnlocks] = useState<string[]>([]),
    [storageWarning, setStorageWarning] = useState(false);
  const visited = useRef<NextScreen[]>([getRoute()]);
  const lastDay = useRef(localDay());
  const focus = useRef<HTMLDivElement>(null);
  const awards = useMemo(() => getAwardProgress(state), [state]);
  const reduced = useReducedMotion();
  const animate = state.prefs.motion && !reduced;
  const go = useCallback((s: NextScreen) => {
    if (getRoute() !== s) location.hash = s;
  }, []);
  const back = useCallback(() => {
    if (visited.current.length > 1) window.history.back();
    else go("home");
  }, [go]);
  useEffect(() => {
    telegram.ready();
    const hash = () => {
      const s = getRoute();
      const trail = visited.current;
      if (trail.length > 1 && trail.at(-2) === s) trail.pop();
      else if (trail.at(-1) !== s) trail.push(s);
      setScreen(s);
      setPending(null);
      setUnlocks([]);
      window.scrollTo(0, 0);
      focus.current?.focus({ preventScroll: true });
    };
    window.addEventListener("hashchange", hash);
    return () => window.removeEventListener("hashchange", hash);
  }, []);
  useEffect(() => {
    document.title = titles[screen] + " · bop Math";
    return telegram.back(
      screen !== "home",
      screen === "solve" ? () => go("home") : back,
    );
  }, [screen, back, go]);
  useEffect(() => {
    setStorageWarning(!repo.save(state));
  }, [state]);
  useEffect(() => {
    const refresh = () => {
      const today = localDay();
      if (today !== lastDay.current) {
        lastDay.current = today;
        setState((s) => derive(s));
      }
    };
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, []);
  const begin = (s: SessionData) => {
    setPending(null);
    setState((v) => ({ ...v, active: s }));
    go("solve");
  };
  const launch: Launch = (mode, ids, title) => {
    const s = createSession(
      mode,
      ids.filter((id) => bank.has(id)),
      title,
    );
    if (!s.ids.length) return;
    if (state.active) {
      setPending(s);
      return;
    }
    begin(s);
  };
  const finish = (s: SessionData) => {
    if (state.history.some((r) => r.id === "run-" + s.startedAt)) return;
    const next = completeSession(state, s),
      newAwards = getNewAwards(state, next).map((a) => a.id);
    setState({ ...next, lastAwards: newAwards });
    go("result");
    if (newAwards.length) telegram.success();
  };
  const pins = (ids: string[]) => {
    const next = [...new Set(ids)]
      .filter((id) => awards.some((a) => a.id === id && a.earned))
      .slice(0, 3);
    setFavorites(next);
    try {
      localStorage.setItem("bop.next.favorites", JSON.stringify(next));
    } catch {
      setStorageWarning(true);
    }
  };
  const showAward = awards.find((a) => a.id === unlocks[0]);
  const update = (p: Partial<Preferences>) =>
    setState((s) => ({ ...s, prefs: { ...s.prefs, ...p } }));
  const active = state.active;
  return (
    <MotionConfig reducedMotion={animate ? "user" : "always"}>
      <div className="nx" data-motion={animate ? "on" : "off"}>
        {screen !== "solve" && (
          <header className="nx-top">
            <div>
              <a href="#home" aria-label="bop Math · Сегодня">
                <img
                  alt="bop Math"
                  src="./bop/wordmark.png"
                  width="94"
                  height="38"
                />
              </a>
              <a
                className="nx-avatar"
                href="#profile"
                aria-label="Открыть профиль"
              >
                <img
                  src={"./bop/" + state.prefs.avatar + ".webp"}
                  width="33"
                  height="33"
                  alt=""
                />
              </a>
            </div>
          </header>
        )}
        {storageWarning && (
          <p className="nx-storage" role="status">
            Хранилище недоступно. Прогресс сохранится до закрытия страницы.
          </p>
        )}
        <main
          ref={focus}
          tabIndex={-1}
          className={"nx-main nx-screen-" + screen}
        >
          <AnimatePresence initial={false} mode="wait">
            <motion.div
              key={screen}
              initial={animate ? { opacity: 0, y: 6 } : false}
              animate={{ opacity: 1, y: 0 }}
              exit={animate ? { opacity: 0 } : undefined}
              transition={{ duration: animate ? 0.13 : 0 }}
            >
              <Suspense
                fallback={
                  <p className="nx-loading" role="status">
                    Загрузка…
                  </p>
                }
              >
                {screen === "home" && (
                  <Today state={state} go={go} launch={launch} />
                )}
                {screen === "catalog" && <Catalog launch={launch} />}
                {screen === "solve" &&
                  (active ? (
                    <Solve
                      session={active}
                      onChange={(s) => setState((v) => ({ ...v, active: s }))}
                      onFinish={finish}
                      exit={() => go("home")}
                    />
                  ) : (
                    <div className="nx-empty">
                      <h1>Время тренировки</h1>
                      <p>Выбери тему, чтобы начать.</p>
                      <Action onPress={() => go("catalog")}>
                        Выбрать тему
                      </Action>
                    </div>
                  ))}
                {screen === "exam" && <Exams state={state} launch={launch} />}
                {screen === "result" && (
                  <>
                    {state.lastAwards.length > 0 && (
                      <button
                        className="nx-award-alert"
                        onClick={() => setUnlocks(state.lastAwards)}
                      >
                        <img
                          alt=""
                          src="./bop/win.webp"
                          width="49"
                          height="52"
                        />
                        <span>
                          Открыта награда
                          <strong>
                            {
                              awards.find((a) => a.id === state.lastAwards[0])
                                ?.title
                            }
                          </strong>
                        </span>
                        <span>Получить →</span>
                      </button>
                    )}
                    <Result state={state} go={go} launch={launch} />
                  </>
                )}
                {["league", "season", "daily", "progress"].includes(screen) && (
                  <Arena
                    screen={screen}
                    state={state}
                    go={go}
                    launch={launch}
                  />
                )}
                {screen === "awards" && (
                  <Awards
                    awards={awards}
                    favorites={favorites}
                    onFavorites={pins}
                  />
                )}
                {screen === "profile" && (
                  <Profile
                    state={state}
                    go={go}
                    update={update}
                    awards={awards}
                    favorites={favorites}
                  />
                )}
              </Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
        {screen !== "solve" && (
          <Tabbar>
            {tabs.map(([s, text, Icon]) => (
              <Tabbar.Item
                key={s}
                selected={section(screen) === s}
                text={text}
                onClick={() => {
                  haptic();
                  go(s);
                }}
              >
                <Icon size={22} strokeWidth={1.85} />
              </Tabbar.Item>
            ))}
          </Tabbar>
        )}
        <Sheet
          title="Начать новую тренировку?"
          description="Текущий подход можно продолжить или заменить выбранной подборкой."
          open={!!pending}
          onOpenChange={(v) => {
            if (!v) setPending(null);
          }}
        >
          <Action onPress={() => pending && begin(pending)}>
            Начать новую
          </Action>
          <button
            className="nx-inline"
            onClick={() => {
              setPending(null);
              go("solve");
            }}
          >
            <ArrowLeft size={16} /> Продолжить текущую
          </button>
        </Sheet>
        {showAward && (
          <Suspense>
            <Reveal
              key={showAward.id}
              motionEnabled={state.prefs.motion}
              award={showAward}
              onClose={() => {
                setUnlocks((q) => q.slice(1));
                setState((s) => ({
                  ...s,
                  lastAwards: s.lastAwards.filter((id) => id !== showAward.id),
                }));
              }}
            />
          </Suspense>
        )}
      </div>
    </MotionConfig>
  );
}
