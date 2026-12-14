import { useReturning } from "./bop-live/useReturning";
import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { Switch } from "@astryxdesign/core/Switch";
import { MotionConfig } from "motion/react";
import {
  api,
  bootstrap,
  ApiError,
  errorLabel,
  loadMaterial,
  setLocalKey,
  supportsLocal,
  uploadPhoto,
  uuid,
  type Bootstrap,
} from "./api";
import { examFocusRequest, practiceNodeForFamily, progressHash, resultHash, type PracticeRequest } from "./practice-model";
import { examHomeGoal, examTotals, examTypeCount } from "./exam-progress";
import type { ServerSolveAction, ServerSolveSession } from "./server-solve";
import type { AppState } from "../store";
import { ClubNav, goScreen, leaveSolver, useNavigation } from "./navigation";
import { setAccountHaptics, useDevice } from "./device";
const DeviceSettings = lazy(() =>
  import("./DeviceSettings").then((module) => ({
    default: module.DeviceSettings,
  })),
);
import { ProfileHeading, ProfileIdentity, StudyShortcuts } from "./ProfilePresentation";
import { TrainingStatus } from "./TrainingStatus";
import { BopBeat } from "./BopBeat";
import { Action, LinkRow, Sheet } from "./controls";
import { describeAward } from "./live-award-model";
import { CandidateHeader } from "./CandidateHeader";
import { hybridOptions, liveHybridData } from "./hybrid-data";
import { ChevronRight, ProductIcon, type ProductIconName } from "./icons";
import { telegram } from "../telegram";
import { titles, type NextScreen } from "./model";
const LiveArena = lazy(() => import("./LiveArena"));
const LiveProgress = lazy(() => import("./LiveProgress"));
const Collection = lazy(() => import("./LiveCollection"));
const Shelf = lazy(() =>
  import("./LiveCollection").then((m) => ({ default: m.FavoriteShelf })),
);
const Reveal = lazy(() =>
  import("./LiveCollection").then((m) => ({ default: m.NewAward })),
);
const Practice = lazy(() => import("./Practice"));
const ExamEntry = lazy(() => import("./ExamEntry"));
const ServerSolve = lazy(() =>
  import("./server-solve").then((m) => ({ default: m.ServerSolve })),
);
const Studio = import.meta.env.MODE === "pilot" ? null : lazy(() => import("./Studio"));
const HybridHome = lazy(() => import("./HybridHome"));
const hybrid = hybridOptions(location.search);
type Start =
  | PracticeRequest
  | { mode: "challenge" }
  | { mode: "mistakes"; record_id: string };
const empty: AppState = {
  version: 1,
  prefs: { avatar: "avatar", title: "Участник клуба", goal: 5, motion: true },
  xp: 0,
  weekXp: 0,
  todaySolved: 0,
  streak: 0,
  mastery: [],
  history: [],
  lastAwards: [],
  active: null,
};
function EventRow({
  icon,
  label,
  note,
  onClick,
}: {
  icon: ProductIconName;
  label: string;
  note: string;
  onClick: () => void;
}) {
  return (
    <button className="nx-event" onClick={onClick}>
      <ProductIcon name={icon} size={38} />
      <span>
        <b>{label}</b>
        <small>{note}</small>
      </span>
      <ChevronRight size={17} />
    </button>
  );
}
function Metric({
  label,
  progress,
  target,
}: {
  label: string;
  progress: number;
  target: number;
}) {
  return (
    <div className="club-metric">
      <span>{label}</span>
      <b>
        {Math.min(progress, target)} / {target}
      </b>
      <progress value={Math.min(progress, target)} max={target} />
    </div>
  );
}
function requestedResultId() {
  if (!location.hash.startsWith("#result?")) return null;
  const id = new URLSearchParams(location.hash.split("?")[1]).get("session");
  return id && /^[0-9a-f-]{36}$/i.test(id) ? id : null;
}

export default function LiveApp() {
  const screen = useNavigation(),
    device = useDevice();
  const [data, setData] = useState<Bootstrap | null>(null),
    [session, setSession] = useState<ServerSolveSession | null>(null);
  const returning = useReturning(!!data);
  const [resultId, setResultId] = useState(requestedResultId);
  const [archived, setArchived] = useState<ServerSolveSession | null>(null);
  const [resultError, setResultError] = useState<string>();
  const [resultRetry, setResultRetry] = useState(0);
  // A finished session can arrive before its updated progress projection.
  const [awaitingProgressFor, setAwaitingProgressFor] = useState<string | null>(null);
  const [failure, setFailure] = useState<{ reason: unknown } | null>(null),
    [busy, setBusy] = useState(false),
    [compose, setCompose] = useState(false),
    [authKey, keyInput] = useState("");
  const error = failure ? errorLabel(failure.reason) : "";
  const authFailed = failure?.reason instanceof ApiError &&
    (failure.reason.status === 401 || failure.reason.status === 403);
  const [pending, setPending] = useState<Start | null>(null);
  const [leaveLeagueWeek, setLeaveLeagueWeek] = useState<string>();
  const [revealId, setRevealId] = useState<string>();
  const unseenAwards = data?.awards.filter((award) => award.earned && !award.seen_at) ?? [];
  const [recommendationChanged, setRecommendationChanged] = useState(false);
  const actionVersion = useRef(0);
  const solverBack = useRef<(() => void) | null>(null);
  const lastRecommendation = useRef<string | undefined>(undefined);
  useEffect(() => {
    if (hybrid.enabled && hybrid.theme) document.documentElement.dataset.theme = hybrid.theme;
  }, []);
  const ids = useRef(new Map<string, string>()),
    draftRevision = useRef(0),
    locked = useRef(false);
  useEffect(() => {
    setAccountHaptics(data?.preferences.haptics);
    return () => setAccountHaptics(undefined);
  }, [data?.preferences.haptics]);
  const stableId = (key: string) => {
    const id = ids.current.get(key) ?? uuid();
    ids.current.set(key, id);
    return id;
  };
  const refresh = useCallback(async (signal?: AbortSignal) => {
    const version = actionVersion.current;
    const next = await bootstrap(signal);
    if (signal?.aborted) return;
    if (version !== actionVersion.current) return;
    setData(next);
    setAwaitingProgressFor(null);
    if (hybrid.enabled && next.personal_plan?.length) {
      const signature = JSON.stringify(next.personal_plan.map((item) => item.family_id));
      setRecommendationChanged(lastRecommendation.current !== undefined && lastRecommendation.current !== signature);
      lastRecommendation.current = signature;
    }
    setSession(
      (previous) =>
        next.active_session ??
        (previous?.status === "completed" ? previous : null),
    );
    setFailure(null);
  }, []);
  useEffect(() => {
    const update = () => setResultId(requestedResultId());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const finished = resultId
    ? archived?.id === resultId ? archived : session?.id === resultId && session.status !== "active" ? session : null
    : session?.status !== "active" ? session : null;
  const displayedSession = screen === "result" ? finished : session;
  const pendingResult = !!finished?.result?.game_pending;
  useEffect(() => {
    if (!resultId) return;
    const ctrl = new AbortController();
    setResultError(undefined);
    void api<ServerSolveSession>("/sessions/" + resultId, "GET", undefined, ctrl.signal)
      .then((saved) => {
        if (ctrl.signal.aborted) return;
        if (saved.status === "active") {
          setResultError(resultId);
          return;
        }
        setArchived(saved);
      }, () => {
        if (!ctrl.signal.aborted) setResultError(resultId);
      });
    return () => ctrl.abort();
  }, [resultId, resultRetry]);
  useEffect(() => {
    if (screen !== "result" || !resultId || !pendingResult) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const update = async () => {
      try {
        if (!document.hidden && !locked.current) {
          const saved = await api<ServerSolveSession>("/sessions/" + resultId, "GET", undefined, ctrl.signal);
          if (!saved.result?.game_pending && !ctrl.signal.aborted) {
            setArchived(saved);
            await refresh(ctrl.signal);
          }
        }
      } catch {
        // The next check can recover without replacing the saved learning result.
      } finally {
        if (!ctrl.signal.aborted) timer = setTimeout(() => void update(), 5000);
      }
    };
    timer = setTimeout(() => void update(), 5000);
    return () => { ctrl.abort(); clearTimeout(timer); };
  }, [screen, resultId, pendingResult, refresh]);
  useEffect(() => {
    const ctrl = new AbortController();
    const update = () => {
      if (!document.hidden && !locked.current)
        void refresh(ctrl.signal).catch((e) => {
          if (!ctrl.signal.aborted) setFailure({ reason: e });
        });
    };
    telegram.ready();
    update();
    document.addEventListener("visibilitychange", update);
    return () => {
      ctrl.abort();
      document.removeEventListener("visibilitychange", update);
    };
  }, [refresh]);
  useEffect(() => {
    document.title = titles[screen] + " · bop Math";
    return telegram.back(screen !== "home", () => {
      if (screen === "solve" && solverBack.current) return solverBack.current();
      if (history.length > 1) history.back();
      else goScreen("home");
    });
  }, [screen]);
  async function perform(task: () => Promise<void>) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setFailure(null);
    try {
      await task();
    } catch (e) {
      setFailure({ reason: e });
      if (e instanceof ApiError && e.status === 409)
        await refresh().catch(() => {});
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  async function start(request: Start, replace = false) {
    if (session?.status === "active" && !replace) {
      setPending(request);
      return;
    }
    await perform(async () => {
      if (replace && session?.item) {
        const key = "abandon" + session.id;
        await api("/sessions/" + session.id + "/abandon", "POST", {
          item_id: session.item.id,
          request_id: stableId(key),
        });
        setSession(null);
      }
      setPending(null);
      const key = "start" + JSON.stringify(request);
      const next = await api<ServerSolveSession>("/sessions", "POST", {
        ...request,
        request_id: stableId(key),
      });
      actionVersion.current++;
      ids.current.delete(key);
      setSession(next);
      goScreen("solve");
      setCompose(false);
    });
  }
  async function action(a: ServerSolveAction) {
    if (!session) return;
    const path = "/sessions/" + session.id + "/" + a.type;
    if (a.type === "draft") {
      draftRevision.current =
        Math.max(draftRevision.current, session.item?.draft_revision ?? 0) + 1;
      const saved = await api<ServerSolveSession>(path, "PUT", {
        answer: a.answer ?? "",
        item_id: a.itemId,
        revision: draftRevision.current,
        attempt: session.item?.attempts,
      });
      const item = saved.item;
      if (item && saved.id === session.id && item.id === a.itemId) {
        actionVersion.current++;
        setSession((current) => current?.id === saved.id && current.status === "active" &&
          current.item?.id === item.id && current.item.attempts === item.attempts &&
          current.item.outcome === "issued" && (current.item.draft_revision ?? 0) <= (item.draft_revision ?? 0)
          ? { ...current, item: { ...current.item, draft: item.draft, draft_revision: item.draft_revision } } : current);
      }
      return;
    }
    const key = JSON.stringify([
      session.id,
      a.type,
      a.itemId,
      a.attempt,
      a.answer,
      a.file?.lastModified,
    ]);
    try {
      const next =
        a.type === "photo" && a.file
          ? await uploadPhoto(
              "/sessions/" + session.id + "/written-check",
              a.file,
              a.itemId,
              a.revision ?? 0,
            )
          : await api<ServerSolveSession>(path, "POST", {
              request_id: stableId(key),
              item_id: a.itemId,
              ...(a.type === "answer"
                ? { answer: a.answer, attempt: a.attempt ?? 0 }
                : {}),
            });
      actionVersion.current++;
      ids.current.delete(key);
      if (next.status !== "active") setAwaitingProgressFor(next.id);
      setSession(next);
      setFailure(null);
      if (next.status !== "active") {
        setResultId(next.id);
        location.hash = resultHash(next.id);
        await refresh();
      }
    } catch (e) {
      setFailure({ reason: e });
      throw e;
    }
  }
  async function preference(patch: Record<string, unknown>) {
    await perform(async () => {
      await api("/preferences", "PUT", patch);
      await refresh();
    });
  }
  const game = data?.arena,
    progress = data?.progress;
  const exam = progress?.exam;
  const examSummary = exam && examTotals(exam);
  const jump = goScreen,
    dailyGoal = game?.daily_goal;
  const active = session?.status === "active";
  const personalPlan = data?.personal_plan?.[0];
  const homeGoal = exam && examHomeGoal(exam, active ? session.item?.number : progress?.history[0]?.number, active ? undefined : personalPlan?.number);
  const personalReason = exam && !active ? personalPlan?.reason : undefined;
  const personal = () =>
    active
      ? jump("solve")
      : void start({ mode: "personal", count: device.prefs.count });
  const live = data && {
    catalog: data.catalog,
    progress: data.progress,
    launch: start,
    activeMode: active ? session.mode : undefined,
    mistakeCount: data.progress.errors_total,
    motion: data.preferences.motion,
    personalAvailable: true,
    personalReason,
    recommendedNode:
      (data.personal_plan?.[0] && practiceNodeForFamily(data.catalog, data.personal_plan[0].family_id)) ??
      (exam ? Object.entries(exam.types)
        .filter(([, state]) => state.stage === "gap" || state.stage === "check" || state.review_due)
        .map(([id]) => practiceNodeForFamily(data.catalog, id))
        .find(Boolean) : Object.entries(data.progress.skills ?? data.progress.families)
        .filter(([, v]) => ["gap", "reopened", "practice"].includes(v.stage))
        .map(([id]) => practiceNodeForFamily(data.catalog, id))
        .find(Boolean)),
  };
  const arenaScreen = (
    ["league", "season", "daily", "challenges"] as NextScreen[]
  ).includes(screen);
  const targetAward = data?.awards
    .filter((a) => !a.earned && a.target > 0)
    .sort((a, b) => b.current / b.target - a.current / a.target)[0];
  const reveal = data?.awards.find((award) => award.id === revealId);
  const resultAwards = (displayedSession?.result?.award_ids ?? []).flatMap((id) => {
    const award = data?.awards.find((candidate) => candidate.id === id);
    return award && !award.seen_at ? [award] : [];
  });
  const markSeen = useCallback(async (id: string) => {
    try {
      await api("/awards/seen", "POST", { ids: [id] });
      setData((current) => current && ({ ...current, awards: current.awards.map((award) =>
        award.id === id ? { ...award, seen_at: award.seen_at ?? new Date().toISOString() } : award) }));
    } catch (reason) { setFailure({ reason }); }
  }, []);
  const hybridHome = hybrid.enabled && screen === "home";
  return (
    <MotionConfig
      reducedMotion={data?.preferences.motion === false ? "always" : "user"}
    >
      <div className="nx" data-candidate={hybrid.enabled || undefined} data-preview-art={hybridHome ? "hybrid" : undefined}>
        {screen !== "solve" && <CandidateHeader
          avatar={data?.preferences.avatar ?? "avatar"}
          days={hybridHome ? game?.streak : undefined}
          mode={hybridHome ? undefined : "Учётная запись"}
        />}
        <main className={"nx-main nx-screen-" + screen} aria-busy={busy}>
          {error && data && (
            <div className="club-error" role="alert">
              {error}{" "}
              <button onClick={() => void perform(() => refresh())}>
                Обновить
              </button>
            </div>
          )}
          {!data &&
            (!error ? (
              <TrainingStatus title="Загружаем твою практику…" />
            ) : <>
              {authFailed ? (
                <TrainingStatus kind="error" title={error} />
              ) : (
                <TrainingStatus
                  kind="error"
                  title="Не удалось загрузить практику"
                  detail={error}
                  onRetry={() => void perform(() => refresh())}
                />
              )}
              {supportsLocal && (
                <form
                  className="club-settings"
                  onSubmit={(e) => {
                    e.preventDefault();
                    setLocalKey(authKey);
                    keyInput("");
                    void perform(() => refresh());
                  }}
                >
                  <label>
                    Ключ локального стенда
                    <input
                      type="password"
                      autoComplete="off"
                      value={authKey}
                      onChange={(e) => keyInput(e.target.value)}
                    />
                  </label>
                  <Action type="submit">Подключиться</Action>
                </form>
              )}
            </>)}
          {data && game && progress && dailyGoal && (
            <Suspense fallback={<TrainingStatus title="Открываем раздел…" />}>
              {hybridHome && (
                <HybridHome
                  returning={returning}
                  data={liveHybridData(data, session, device.prefs.count, busy, [], recommendationChanged)}
                  go={jump}
                  onPersonal={personal}
                  onGoal={(daily_goal) => preference({ daily_goal })}
                  motion={data.preferences.motion}
                />
              )}
              {screen === "home" && !hybridHome && (
                <div className="nx-today">
                  <header className="nx-pageheading">
                    <div>
                      <p>
                        {new Date(game.day + "T12:00:00").toLocaleDateString(
                          "ru-RU",
                          { day: "numeric", month: "long", weekday: "long" },
                        )}
                      </p>
                      <h1>Главная</h1>
                    </div>
                    <span className="nx-streak">
                      <ProductIcon name="streak" size={25} />
                      {game.streak} дн.
                    </span>
                  </header>
                  <div className="nx-home-layout">
                    <section className="nx-practice">
                      <div className="nx-practice-scene">
                        <p className="nx-practice-kind">
                          {active
                            ? "Начатая тренировка"
                            : "Персональная тренировка"}
                        </p>
                        <BopBeat
                          event={
                            active
                              ? "resume"
                              : returning
                                ? "return"
                                : "welcome"
                          }
                        />
                        <p className="nx-practice-plan">
                          {active
                            ? session.position + " из " + session.count
                            : personalReason ?? "Подборка по твоим ответам"}
                        </p>
                      </div>
                      <div className="nx-practice-actions">
                        <Action isDisabled={busy} onPress={personal}>
                          {active ? "Продолжить" : "Начать тренировку"}
                        </Action>
                        <button
                          className="nx-plan"
                          aria-label="Состав тренировки"
                          onClick={() => setCompose(true)}
                        >
                          ≡
                        </button>
                      </div>
                    </section>
                    <section className="club-goal">
                      <Metric label={exam ? "Цель дня · задания с ответом" : "Цель дня"} {...dailyGoal} />
                      <a href={progressHash(homeGoal?.number)}>{homeGoal
                        ? homeGoal.stage === "unchecked" && !progress.total?.answered_tasks
                          ? `Начнём с №${homeGoal.number}`
                          : `№${homeGoal.number} · закреплено ${examTypeCount(homeGoal.confirmed, homeGoal.total)}`
                        : "Мой прогресс"} <ChevronRight size={16} aria-hidden="true" /></a>
                    </section>
                    <section className="nx-agenda">
                      <h2>Сегодня в клубе</h2>
                      <EventRow
                        icon="daily"
                        label="Вызов дня"
                        note={
                          game.daily_challenge.played
                            ? "Результат сохранён"
                            : "Общее задание для участников"
                        }
                        onClick={() => jump("daily")}
                      />
                      <EventRow
                        icon="challenges"
                        label="Испытания"
                        note="Дневные и недельные цели"
                        onClick={() => jump("challenges")}
                      />
                      <EventRow
                        icon="league"
                        label="Недельная лига"
                        note={
                          game.league.rank
                            ? game.league.rank + " место"
                            : "Добровольный зачёт"
                        }
                        onClick={() => jump("league")}
                      />
                      <EventRow
                        icon="awards"
                        label={
                          targetAward
                            ? describeAward(targetAward, data.awards).title
                            : "Коллекция наград"
                        }
                        note={
                          targetAward
                            ? "Следующая награда · " +
                              targetAward.current +
                              " из " +
                              targetAward.target
                            : "Все текущие награды получены"
                        }
                        onClick={() => jump("awards")}
                      />
                    </section>
                  </div>
                </div>
              )}
              {screen === "practice" && live && (
                <Practice
                  state={empty}
                  live={live}
                  go={jump}
                  launch={() => {
                    throw Error("Требуется серверная сессия");
                  }}
                  personalCount={device.prefs.count}
                />
              )}
              {(screen === "solve" || screen === "result") &&
                (displayedSession ? (
                  <ServerSolve
                    session={displayedSession}
                    onAction={action}
                    backHandler={solverBack}
                    loadMaterial={loadMaterial}
                    refresh={refresh}
                    examProgress={exam}
                    examProgressCurrent={awaitingProgressFor !== displayedSession.id}
                    onNextFocus={(focus) => void start(examFocusRequest(focus))}
                    busy={busy}
                    exit={() => displayedSession.status === "active" ? leaveSolver("practice") : goScreen(displayedSession.mode === "exam" ? "exam" : "practice")}
                    awardActions={resultAwards.map((award) => (
                      <button key={award.id} className="nx-award-alert ln-result-award" type="button" onClick={() => setRevealId(award.id)}>
                        <span>Открыта награда<strong>{describeAward(award, data.awards).resultTitle}</strong></span>
                        <ChevronRight size={16} aria-hidden="true" />
                      </button>
                    ))}
                  />
                ) : screen === "result" && resultId ? (
                  resultError === resultId
                    ? <TrainingStatus kind="error" title="Не удалось открыть итог" onRetry={() => setResultRetry((retry) => retry + 1)} />
                    : <TrainingStatus title="Открываем итог…" />
                ) : (
                  <>
                    <h1>Практика</h1>
                    <LinkRow
                      title="Выбрать задание"
                      onClick={() => jump("practice")}
                    />
                  </>
                ))}
              {screen === "exam" && (
                <ExamEntry
                  title="Первая часть ОГЭ"
                  instructions="№1–19 идут по порядку. Ответ можно сохранить или пропустить. После перехода изменить его нельзя. При сдаче ты увидишь первичный балл. XP за пробник не начисляется."
                  taskTotal={data.capabilities.exam_max}
                  scoreMaximum={data.capabilities.exam_max}
                  history={data.progress.exams?.slice(0, 3).map((run) => ({
                    id: run.id,
                    title: "Первая часть ОГЭ",
                    date: new Date(run.day + "T12:00:00").toLocaleDateString("ru-RU", { day: "numeric", month: "long" }),
                    score: run.score,
                    maximum: run.max_points,
                  }))}
                  readResult={async (id) => {
                    const archived = await api<ServerSolveSession>("/sessions/" + id, "GET");
                    if (archived.result?.exam_score == null || archived.result.exam_max == null) throw new Error("Missing exam result");
                    return { correct: archived.result.exam_score, total: archived.result.exam_max,
                      missed: archived.result.exam_max - archived.result.exam_score };
                  }}
                  resume={live?.activeMode === "exam" ? () => jump("solve") : undefined}
                  start={() => void start({ mode: "exam" })}
                  busy={busy}
                />
              )}
              {arenaScreen && <LiveArena game={game} awards={data.awards} screen={screen} busy={busy}
                joinLeague={() => void perform(async () => {
                  await api("/league/membership", "PUT", { participate: true, ends_on: game.league.ends_on });
                  await refresh();
                })}
                requestLeave={() => setLeaveLeagueWeek(game.league.ends_on)}
                train={personal}
                hasActiveTraining={active}
                startChallenge={() => void start({ mode: "challenge" })} />}
              {screen === "profile" && <section className="nx-profile">
                <ProfileHeading onSettings={() => jump("settings")} />
                <ProfileIdentity {...data.preferences} xp={game.xp} streak={game.streak} level={game.level} />
                {unseenAwards.length > 0 && <button className="nx-award-alert" type="button" onClick={() => jump("awards")}>
                  <span>{unseenAwards.some((award) => award.origin === "restored")
                    ? "Награды за прошлые занятия восстановлены" : "Непросмотренные награды"}</span>
                  <span>{unseenAwards.length} <ChevronRight size={16} aria-hidden="true" /></span>
                </button>}
                <Shelf awards={data.awards} ids={data.preferences.favorites} />
                <StudyShortcuts exam={examSummary} />
              </section>}
              {screen === "settings" && (
                <section className="sport-settings">
                  <header className="nx-pageheading"><h1>Настройки</h1></header>
                  <form
                    className="club-settings"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void preference({
                        alias: new FormData(e.currentTarget).get("alias"),
                      });
                    }}
                  >
                    <label>
                      Игровое имя{" "}
                      <input
                        key={data.preferences.alias}
                        name="alias"
                        maxLength={24}
                        defaultValue={data.preferences.alias}
                      />
                    </label>
                    <Action type="submit" isDisabled={busy}>
                      Сохранить имя
                    </Action>
                  </form>
                  <fieldset className="nx-goal-choices">
                    <legend>Аватар</legend>
                    {["avatar", "coach", "phone", "win", "think"].map(
                      (a, i) => (
                        <button
                          key={a}
                          aria-label={
                            [
                              "Портрет",
                              "Тренер",
                              "С телефоном",
                              "Победа",
                              "Размышление",
                            ][i]
                          }
                          aria-pressed={a === data.preferences.avatar}
                          disabled={busy}
                          onClick={() => void preference({ avatar: a })}
                        >
                          <img
                            src={"./bop/" + a + ".webp"}
                            width="39"
                            height="40"
                            alt=""
                          />
                        </button>
                      ),
                    )}
                  </fieldset>
                  <div className="nx-motion-setting">
                    <Switch label="Анимации" labelPosition="start" value={data.preferences.motion}
                      isDisabled={busy} onChange={(motion) => void preference({ motion })} />
                  </div>
                  <fieldset className="nx-goal-choices">
                    <legend>Дневная цель</legend>
                    <p>Ответь на выбранное число разных заданий за день. Попытка с ошибкой тоже считается.</p>
                    {[3, 5, 10].map((n) => (
                      <button
                        key={n}
                        disabled={busy}
                        aria-pressed={dailyGoal.target === n}
                        onClick={() => void preference({ daily_goal: n })}
                      >
                        {n}
                      </button>
                    ))}
                  </fieldset>
                  <DeviceSettings
                    prefs={{
                      ...device.prefs,
                      haptics: data.preferences.haptics ?? device.prefs.haptics,
                    }}
                    change={(patch) => {
                      if (patch.haptics !== undefined)
                        void preference({ haptics: patch.haptics });
                      else device.change(patch);
                    }}
                  />
                </section>
              )}
              {screen === "progress" && (
                <LiveProgress
                  data={data}
                  launch={(request) => void start(request)}
                  busy={busy}
                  replay={(id) =>
                    void start({ mode: "mistakes", record_id: id })
                  }
                />
              )}
              {screen === "awards" && (
                <Collection
                  awards={data.awards}
                  favorites={data.preferences.favorites}
                  onSeen={markSeen}
                  onPin={(favorites) => preference({ favorites })}
                />
              )}
              {reveal && (
                <Reveal
                  award={reveal}
                  onSeen={markSeen}
                  awards={data.awards}
                  openCollection={() => { setRevealId(undefined); goScreen("awards"); }}
                  close={() => {
                    setRevealId(undefined);
                  }}
                />
              )}
              {screen === "studio" && Studio && <Studio />}
            </Suspense>
          )}
        </main>
        {data && screen !== "solve" && <ClubNav screen={screen} />}
        <Sheet
          open={compose}
          onOpenChange={setCompose}
          title="Состав тренировки"
        >
          <p>
            {active
              ? "Текущее задание " + session.position + " из " + session.count
              : device.prefs.count +
                " заданий. Сервер подберёт типы по твоей истории и выдаст их по очереди."}
          </p>
          {!active && data?.personal_plan?.length ? (
            <ol className="club-plan">
              {data.personal_plan
                .slice(0, device.prefs.count)
                .map((part, i) => (
                  <li key={part.family_id + i}>
                    <b>
                      №{part.number} · {part.title}
                    </b>
                    <small>{part.reason}</small>
                  </li>
                ))}
            </ol>
          ) : null}
          <Action onPress={personal}>{active ? "Продолжить" : "Начать"}</Action>
        </Sheet>
        <Sheet
          open={!!leaveLeagueWeek}
          onOpenChange={(opened) => { if (!opened) setLeaveLeagueWeek(undefined); }}
          title="Выйти из рейтинга?"
        >
          <p>Твоё место скроется. Будущие недели пропустишь, пока снова не подключишь участие.
            Если вернёшься до конца недели, набранные очки сохранятся.</p>
          <Action onPress={() => setLeaveLeagueWeek(undefined)}>Остаться в рейтинге</Action>
          <button className="nx-inline" type="button" disabled={busy} onClick={() => {
            if (!leaveLeagueWeek) return;
            const endsOn = leaveLeagueWeek;
            setLeaveLeagueWeek(undefined);
            void perform(async () => {
              await api("/league/membership", "PUT", { participate: false, ends_on: endsOn });
              await refresh();
            });
          }}>Подтвердить выход</button>
        </Sheet>
        <Sheet
          open={!!pending}
          onOpenChange={(opened) => {
            if (!opened) setPending(null);
          }}
          title="Уже есть тренировка"
        >
          <p>
            Продолжи с сохранённого задания или заверши текущий подход и открой
            выбранный.
          </p>
          <Action
            onPress={() => {
              setPending(null);
              jump("solve");
            }}
          >
            Продолжить занятие
          </Action>
          <button
            className="nx-inline"
            disabled={busy}
            onClick={() => pending && void start(pending, true)}
          >
            Открыть выбранную тренировку
          </button>
        </Sheet>
      </div>
    </MotionConfig>
  );
}
