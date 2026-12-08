import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  Award,
  BookOpen,
  ChartNoAxesColumnIncreasing,
  ChevronRight,
  CircleUserRound,
  Flag,
  Flame,
  GraduationCap,
  House,
  Menu,
  Timer,
  Trophy,
  X,
  Zap,
} from "lucide-react";
import { Home, asset } from "./Home";
import {
  challengeIds,
  completeSession,
  derive,
  type AppState,
  type LearningRepository,
} from "./store";
import { getNewAwards } from "./rewards";
import { createSession, type SessionData } from "./session-model";
import { telegram } from "./telegram";
const Session = lazy(() => import("./Session"));
const Results = lazy(() => import("./Results"));
const Training = lazy(() => import("./Training"));
const Community = lazy(() => import("./Community"));

const mainNav = [
  { id: "home", name: "Главная", Icon: House },
  { id: "practice", name: "Практика", Icon: BookOpen },
  { id: "exam", name: "Экзамен", Icon: Timer },
  { id: "progress", name: "Прогресс", Icon: ChartNoAxesColumnIncreasing },
];
const extraNav = [
  { id: "daily", name: "Испытание дня", Icon: Zap },
  { id: "league", name: "Лиги", Icon: Trophy },
  { id: "awards", name: "Достижения", Icon: Award },
  { id: "season", name: "Сезоны", Icon: Flag },
];
const labels: Record<string, string> = Object.fromEntries(
  [...mainNav, ...extraNav].map((n) => [n.id, n.name]),
);
Object.assign(labels, {
  profile: "Профиль",
  session: "Решение задач",
  results: "Результаты",
  mistakes: "Работа над ошибками",
  weekly: "Вариант недели",
});
function pageName() {
  const id = window.location.hash.slice(1);
  return Object.hasOwn(labels, id) ? id : "home";
}
function navigate(page: string) {
  window.location.hash = page;
}

type Start = { mode: string; ids: string[]; title: string };
function ConfirmReplace({
  cancel,
  replace,
}: {
  cancel: () => void;
  replace: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={ref} className="replace-dialog" onCancel={cancel}>
      <h2>Начать другую тренировку?</h2>
      <p>Ответы из незавершённой сессии будут сброшены.</p>
      <div>
        <button autoFocus onClick={cancel}>
          Остаться
        </button>
        <button className="primary-btn" onClick={replace}>
          Начать новую
        </button>
      </div>
    </dialog>
  );
}

export default function App({
  initial,
  repository,
}: {
  initial: AppState;
  repository: LearningRepository;
}) {
  const [state, setState] = useState(initial);
  const writes = useRef(Promise.resolve());
  const [page, setPage] = useState(pageName);
  const [more, setMore] = useState(false);
  const [pending, setPending] = useState<Start | null>(null);
  const [saveError, setSaveError] = useState(false);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    telegram.ready();
    const onHash = () => {
      if (!history.state && location.hash !== "#home")
        history.replaceState({ bop: true }, "");
      setPage(pageName());
      setMore(false);
      window.scrollTo(0, 0);
      main.current?.focus({ preventScroll: true });
    };
    window.addEventListener("hashchange", onHash);
    const update = () => setState((s) => derive(s));
    const tick = setInterval(update, 60000);
    window.addEventListener("pageshow", update);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("pageshow", update);
      clearInterval(tick);
    };
  }, []);
  useEffect(() => {
    document.title = labels[page] + " · bop Math";
  }, [page]);
  useEffect(() => {
    writes.current = writes.current.then(async () => {
      try {
        setSaveError(!(await repository.save(state)));
      } catch {
        setSaveError(true);
      }
    });
    document.documentElement.dataset.motion = state.prefs.motion ? "on" : "off";
  }, [state, repository]);
  useEffect(() => {
    if (!more) return;
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMore(false);
        document
          .querySelector<HTMLButtonElement>(".bottom-nav button")
          ?.focus();
      }
    };
    window.addEventListener("keydown", close);
    document.querySelector<HTMLAnchorElement>("#more-nav nav a")?.focus();
    return () => window.removeEventListener("keydown", close);
  }, [more]);
  useEffect(
    () =>
      telegram.back(page !== "home" || more, () => {
        const dialog =
          document.querySelector<HTMLDialogElement>("dialog[open]");
        if (dialog) {
          dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
          return;
        }
        if (more) setMore(false);
        else if (page !== "home") {
          if (history.state?.bop) history.back();
          else navigate("home");
        }
      }),
    [page, more],
  );
  useEffect(() => {
    if (page === "session" && !state.active)
      location.replace(
        "#" + (state.history[0]?.id.startsWith("run-") ? "results" : "home"),
      );
  }, [page, state.active]);
  function launch(request: Start) {
    setState((s) => ({
      ...s,
      active: createSession(request.mode, request.ids, request.title),
    }));
    navigate("session");
  }
  function start(mode: string, ids: string[], title: string) {
    if (!ids.length) return;
    if (
      state.active &&
      state.active.mode === mode &&
      state.active.title === title &&
      ids.join() === state.active.ids.join()
    ) {
      navigate("session");
      return;
    }
    const request = { mode, ids, title };
    if (state.active) setPending(request);
    else launch(request);
  }
  const finish = useCallback((session: SessionData) => {
    setState((prev) => {
      const next = completeSession(prev, session);
      return next === prev
        ? prev
        : { ...next, lastAwards: getNewAwards(prev, next).map((a) => a.id) };
    });
    telegram.success();
    window.location.replace("#results");
  }, []);
  const isTraining =
    page === "practice" || page === "exam" || page === "progress";
  const isCommunity =
    page === "daily" ||
    page === "league" ||
    page === "season" ||
    page === "profile" ||
    page === "awards";
  const isPractice =
    page === "session" || page === "results" || page === "mistakes";
  const examContext =
    page === "weekly" ||
    (page === "session" && state.active?.mode === "exam") ||
    (page === "results" && state.history[0]?.mode === "exam");
  const activeSection = examContext ? "exam" : isPractice ? "practice" : page;
  function navLink({ id, name, Icon }: (typeof mainNav)[number]) {
    return (
      <a
        key={id}
        href={"#" + id}
        aria-current={activeSection === id ? "page" : undefined}
        onClick={() => setMore(false)}
      >
        <Icon size={20} />
        <span>{name}</span>
      </a>
    );
  }
  return (
    <div className="app-shell">
      <a
        className="skip"
        href="#main-view"
        onClick={(e) => {
          e.preventDefault();
          main.current?.focus();
        }}
      >
        К содержимому
      </a>
      <aside className="sidebar">
        <a href="#home" className="brand" aria-label="bop Math — главная">
          <i aria-hidden="true" />
          <img
            src={import.meta.env.BASE_URL + "bop/wordmark.png"}
            alt="bop Math"
          />
        </a>
        <nav className="side-nav" aria-label="Разделы">
          <div>{mainNav.map(navLink)}</div>
          <div>{extraNav.map(navLink)}</div>
        </nav>
        <div className="side-foot">
          <GraduationCap size={19} />
          <span>ОГЭ по математике</span>
        </div>
      </aside>
      <div className="app-column">
        <header className="app-bar">
          <div className="desktop-crumb">
            <span>Мой кабинет</span>
            <ChevronRight size={14} />
            <b>{labels[page]}</b>
          </div>
          <a
            href="#home"
            className="brand mobile-brand"
            aria-label="bop Math — главная"
          >
            <i />
            <img
              src={import.meta.env.BASE_URL + "bop/wordmark.png"}
              alt="bop Math"
            />
          </a>
          <div className="top-status">
            <span title="Серия дней">
              <Flame size={18} />
              {state.streak}
            </span>
            <a href="#profile" title="Опыт профиля">
              <Zap size={16} />
              {state.xp} XP
            </a>
            <a href="#profile" className="avatar-link" aria-label="Мой профиль">
              <img src={asset(state.prefs.avatar)} alt="" />
            </a>
          </div>
        </header>
        <main className="main-view" tabIndex={-1} id="main-view" ref={main}>
          {saveError && (
            <p role="status">
              Хранилище браузера недоступно. Прогресс сохранится до закрытия
              страницы.
            </p>
          )}
          <Suspense fallback={<div role="status">Открываем раздел…</div>}>
            {page === "home" && (
              <Home
                state={state}
                go={navigate}
                begin={(ids, title) => start("practice", ids, title)}
              />
            )}
            {(isTraining || page === "weekly" || page === "mistakes") && (
              <Training
                key={page}
                state={state}
                go={navigate}
                page={
                  isTraining ? page : page === "weekly" ? "exam" : "practice"
                }
                initialMode={page === "weekly" ? "weekly" : undefined}
                initialErrors={page === "mistakes"}
                start={start}
              />
            )}
            {isCommunity && (
              <Community
                key={page}
                page={page}
                state={state}
                go={navigate}
                start={(mode, title) => start(mode, challengeIds(mode), title)}
                settings={(prefs) =>
                  setState((s) => ({ ...s, prefs: { ...s.prefs, ...prefs } }))
                }
              />
            )}
            {page === "session" && state.active && (
              <Session
                session={state.active}
                onChange={(active) => setState((s) => ({ ...s, active }))}
                onFinish={finish}
              />
            )}
            {page === "results" && (
              <Results
                state={state}
                start={(ids) => start("practice", ids, "Закрепление")}
              />
            )}
          </Suspense>
        </main>
      </div>
      <nav className="bottom-nav" aria-label="Мобильная навигация">
        {mainNav.map(navLink)}
        <button
          aria-expanded={more}
          aria-controls="more-nav"
          onClick={() => setMore(!more)}
        >
          {more ? <X size={20} /> : <Menu size={20} />}
          <span>Ещё</span>
        </button>
      </nav>
      {more && (
        <div className="mobile-menu" id="more-nav">
          <button
            className="menu-scrim"
            aria-label="Закрыть меню"
            onClick={() => setMore(false)}
          />
          <nav aria-label="Другие разделы">
            {extraNav.map(navLink)}
            {navLink({ id: "profile", name: "Профиль", Icon: CircleUserRound })}
          </nav>
        </div>
      )}
      {pending && (
        <ConfirmReplace
          cancel={() => setPending(null)}
          replace={() => {
            launch(pending);
            setPending(null);
          }}
        />
      )}
    </div>
  );
}
