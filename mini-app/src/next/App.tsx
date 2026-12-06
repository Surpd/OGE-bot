import {
  lazy,
  Suspense,
  startTransition,
  useLayoutEffect,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { MotionConfig, motion, useReducedMotion } from "framer-motion";
import { ArrowLeft, ArrowRight } from "./icons";
import {
  ClubNav,
  currentScreen as getRoute,
  goScreen,
  useNavigation,
} from "./navigation";
import { allowsHaptics, useDevice } from "./device";
const DeviceSettings = lazy(() =>
  import("./DeviceSettings").then((module) => ({
    default: module.DeviceSettings,
  })),
);
import {
  bank,
  completeSession,
  derive,
  localDay,
  mockRepository,
  initialState,
  type AppState,
  type Preferences,
} from "../store";
import { createSession, type SessionData } from "../session-model";
import { getAwardProgress, getNewAwards } from "../rewards";
import { telegram } from "../telegram";
import { titles, type NextScreen, type Launch } from "./model";

import { Action, Sheet } from "./controls";
import Today from "./Today";
const Practice = lazy(() => import("./Practice"));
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
const Studio = lazy(() => import("./Studio"));
const Profile = lazy(() => import("./Profile"));
const HomeArt = lazy(() => import("./HomeArt"));
const HybridHome = lazy(() => import("./HybridHome"));
import { StreakBadge } from "./HybridStreak";
import { hybridFixture, hybridOptions, offlineHybridData } from "./hybrid-data";
import { launchPersonalPractice } from "./practice-model";
import { artOptions, sceneState } from "./art-scenes";
const hybrid = hybridOptions(location.search);
const art = artOptions(hybrid.enabled ? "" : location.search);
const preview = !!(art.direction || hybrid.fixture);
const seeded = new URLSearchParams(location.search).get("demo") === "1";
const storageKey = art.direction
  ? "bop.home-art." + art.scene
  : seeded
    ? "bop.next.training.v1"
    : "bop.club.local.v1";
const repo = mockRepository(
  {
    getItem: () => localStorage.getItem(storageKey),
    setItem: (_key, value) => localStorage.setItem(storageKey, value),
  },
  () => {
    const initial = initialState();
    return seeded
      ? initial
      : derive({ ...initial, history: [], lastAwards: [], active: null });
  },
);
function readPins() {
  try {
    const ids: unknown = JSON.parse(
      localStorage.getItem(storageKey + ".favorites") ?? "[]",
    );
    return Array.isArray(ids)
      ? ids.filter((id): id is string => typeof id === "string").slice(0, 3)
      : [];
  } catch {
    return [];
  }
}
export default function App() {
  const [state, setState] = useState<AppState>(() =>
      hybrid.fixture ? hybridFixture(hybrid.fixture) : art.direction ? sceneState(art.scene) : repo.load(),
    ),
    screen = useNavigation(),
    [favorites, setFavorites] = useState<string[]>(readPins);
  const [pending, setPending] = useState<SessionData | null>(null),
    [unlocks, setUnlocks] = useState<string[]>([]),
    [storageWarning, setStorageWarning] = useState(false);
  const device = useDevice();
  const homeSeen = useRef(false);
  const [returning] = useState(() => {
    try {
      const previous = Number(localStorage.getItem("bop.next.lastVisit"));
      return previous > 0 && Date.now() - previous >= 86_400_000;
    } catch {
      return false;
    }
  });
  const visited = useRef<NextScreen[]>([getRoute()]);
  const lastDay = useRef(localDay());
  const focus = useRef<HTMLDivElement>(null);
  const awards = useMemo(() => getAwardProgress(state), [state]);
  const reduced = useReducedMotion();
  const animate = state.prefs.motion && !reduced;
  const go = useCallback((s: NextScreen) => {
    goScreen(s);
  }, []);
  const back = useCallback(() => {
    if (visited.current.length > 1) window.history.back();
    else go("home");
  }, [go]);
  useEffect(() => {
    telegram.ready();
    if (hybrid.enabled && hybrid.theme) document.documentElement.dataset.theme = hybrid.theme;
    else if (art.direction) document.documentElement.dataset.theme = art.theme;
    try {
      if (!preview)
        localStorage.setItem("bop.next.lastVisit", String(Date.now()));
    } catch {
      /* Visiting is optional when storage is unavailable. */
    }
    const hash = () => {
      const s = getRoute();
      const trail = visited.current;
      if (trail.at(-1) === "home") homeSeen.current = true;
      if (trail.length > 1 && trail.at(-2) === s) trail.pop();
      else if (trail.at(-1) !== s) trail.push(s);
      startTransition(() => {
        setPending(null);
        setUnlocks([]);
      });
    };
    window.addEventListener("hashchange", hash);
    return () => window.removeEventListener("hashchange", hash);
  }, []);
  useLayoutEffect(() => {
    focus.current?.focus({ preventScroll: true });
  }, [screen]);
  useEffect(() => {
    document.title = titles[screen] + " · bop Math";
    return telegram.back(
      screen !== "home",
      screen === "solve" ? () => go("home") : back,
    );
  }, [screen, back, go]);
  useEffect(() => {
    if (!preview) setStorageWarning(!repo.save(state));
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
    if (newAwards.length && allowsHaptics()) telegram.success();
  };
  const pins = (ids: string[]) => {
    const next = [...new Set(ids)]
      .filter((id) => awards.some((a) => a.id === id && a.earned))
      .slice(0, 3);
    setFavorites(next);
    if (hybrid.fixture) return;
    try {
      localStorage.setItem(storageKey + ".favorites", JSON.stringify(next));
    } catch {
      setStorageWarning(true);
    }
  };
  const showAward = awards.find((a) => a.id === unlocks[0]);
  const update = (p: Partial<Preferences>) =>
    setState((s) => ({ ...s, prefs: { ...s.prefs, ...p } }));
  const active = state.active;
  const hybridHome = hybrid.enabled && screen === "home";
  return (
    <MotionConfig reducedMotion={animate ? "user" : "always"}>
      <div
        className="nx"
        data-preview-art={hybridHome ? "hybrid" : art.direction}
        data-motion={animate ? "on" : "off"}
      >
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
              {hybridHome && <StreakBadge days={state.streak} />}
              <span className="club-mode" data-hybrid-mode={hybridHome || undefined} title={hybridHome ? hybrid.fixture || seeded ? "Демонстрационные данные" : "Автономные данные на устройстве" : undefined}>
                {hybridHome ? hybrid.fixture || seeded ? "Демо" : "На устройстве" : art.direction
                  ? "Превью · " + art.direction
                  : hybrid.fixture
                    ? "Демонстрационные данные"
                  : seeded
                    ? "Демо с историей"
                    : "Демо на устройстве"}
              </span>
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
          <Suspense
            fallback={
              <p className="nx-loading" role="status">
                Загрузка…
              </p>
            }
          >
            <motion.div
              key={screen}
              initial={animate ? { opacity: 0.8, y: 3 } : false}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: animate ? 0.14 : 0, ease: "easeOut" }}
            >
              {hybridHome && (
                <HybridHome
                  data={offlineHybridData(state, device.prefs.count, new Date(), hybrid.fixture)}
                  go={go}
                  onPersonal={() => active
                    ? go("solve")
                    : launchPersonalPractice(state, go, launch, device.prefs.count)}
                  motion={animate}
                />
              )}
              {screen === "home" && !hybridHome && art.direction && (
                <HomeArt
                  direction={art.direction}
                  state={state}
                  go={go}
                  launch={launch}
                  count={device.prefs.count}
                  theme={art.theme}
                />
              )}
              {screen === "home" && !hybridHome && !art.direction && (
                <Today
                  state={state}
                  go={go}
                  launch={launch}
                  count={device.prefs.count}
                  returning={returning}
                  still={homeSeen.current}
                />
              )}
              {screen === "studio" && <Studio />}
              {screen === "practice" && (
                <Practice
                  state={state}
                  go={go}
                  launch={launch}
                  personalCount={device.prefs.count}
                />
              )}
              {screen === "settings" && (
                <section>
                  <h1>Настройки</h1>
                  <DeviceSettings {...device} />
                </section>
              )}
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
                    <Action onPress={() => go("catalog")}>Выбрать тему</Action>
                  </div>
                ))}
              {screen === "exam" && <Exams state={state} launch={launch} />}
              {screen === "result" && (
                <Result
                  state={state}
                  go={go}
                  launch={launch}
                  awardAction={
                    state.lastAwards.length > 0 && (
                      <button
                        className="nx-award-alert"
                        onClick={() => setUnlocks(state.lastAwards)}
                      >
                        <span>
                          Открыта награда
                          <strong>
                            {
                              awards.find((a) => a.id === state.lastAwards[0])
                                ?.title
                            }
                          </strong>
                        </span>
                        <span>
                          Получить <ArrowRight size={16} aria-hidden="true" />
                        </span>
                      </button>
                    )
                  }
                />
              )}
              {["league", "season", "daily", "challenges", "progress"].includes(
                screen,
              ) && (
                <Arena screen={screen} state={state} go={go} launch={launch} />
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
                  device={device}
                  update={update}
                  awards={awards}
                  favorites={favorites}
                />
              )}
            </motion.div>
          </Suspense>
        </main>
        {screen !== "solve" && <ClubNav screen={screen} />}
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
