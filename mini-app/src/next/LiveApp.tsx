import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { MotionConfig } from "motion/react";
import {
  api,
  ApiError,
  errorLabel,
  loadMaterial,
  setLocalKey,
  supportsLocal,
  uploadPhoto,
  uuid,
  type Bootstrap,
} from "./api";
import type { PracticeRequest } from "./practice-model";
import type { ServerSolveAction, ServerSolveSession } from "./server-solve";
import type { AppState } from "../store";
import { ClubNav, goScreen, useNavigation } from "./navigation";
import { setAccountHaptics, useDevice } from "./device";
const DeviceSettings = lazy(() =>
  import("./DeviceSettings").then((module) => ({
    default: module.DeviceSettings,
  })),
);
import { BopBeat } from "./BopBeat";
import { Action, LinkRow, Sheet } from "./controls";
import { describeAward } from "./live-award-model";
import { StreakBadge } from "./HybridStreak";
import { hybridOptions, liveHybridData } from "./hybrid-data";
import { ChevronRight, ProductIcon, type ProductIconName } from "./icons";
import { telegram } from "../telegram";
import { titles, type NextScreen } from "./model";
const LiveProgress = lazy(() => import("./LiveProgress"));
const Collection = lazy(() => import("./LiveCollection"));
const Shelf = lazy(() =>
  import("./LiveCollection").then((m) => ({ default: m.FavoriteShelf })),
);
const Reveal = lazy(() =>
  import("./LiveCollection").then((m) => ({ default: m.NewAward })),
);
const Practice = lazy(() => import("./Practice"));
const ServerSolve = lazy(() =>
  import("./server-solve").then((m) => ({ default: m.ServerSolve })),
);
const Studio = lazy(() => import("./Studio"));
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
        {progress} / {target}
      </b>
      <progress value={Math.min(progress, target)} max={target} />
    </div>
  );
}
export default function LiveApp() {
  const screen = useNavigation(),
    device = useDevice();
  const [data, setData] = useState<Bootstrap | null>(null),
    [session, setSession] = useState<ServerSolveSession | null>(null);
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [compose, setCompose] = useState(false),
    [authKey, keyInput] = useState("");
  const [pending, setPending] = useState<Start | null>(null);
  const [newAwards, setNewAwards] = useState<string[]>([]);
  const [recommendationChanged, setRecommendationChanged] = useState(false);
  const earned = useRef<Set<string> | null>(null);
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
    const next = await api<Bootstrap>("/bootstrap", "GET", undefined, signal);
    if (signal?.aborted) return;
    const earnedNow = new Set(
      next.awards.filter((a) => a.earned).map((a) => a.id),
    );
    if (earned.current) {
      const fresh = [...earnedNow].filter((id) => !earned.current!.has(id));
      if (fresh.length) setNewAwards((q) => [...new Set([...q, ...fresh])]);
    }
    earned.current = earnedNow;
    const resultId = location.hash.startsWith("#result?")
      ? new URLSearchParams(location.hash.split("?")[1]).get("session")
      : null;
    const finished =
      resultId && /^[0-9a-f-]{36}$/i.test(resultId)
        ? await api<ServerSolveSession>(
            "/sessions/" + resultId,
            "GET",
            undefined,
            signal,
          )
        : null;
    if (signal?.aborted) return;
    setData(next);
    if (hybrid.enabled && next.personal_plan?.length) {
      const signature = JSON.stringify(next.personal_plan.map((item) => item.family_id));
      setRecommendationChanged(lastRecommendation.current !== undefined && lastRecommendation.current !== signature);
      lastRecommendation.current = signature;
    }
    setSession(
      (previous) =>
        finished ??
        next.active_session ??
        (previous?.status === "completed" ? previous : null),
    );
    setError("");
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    const update = () => {
      if (!document.hidden && !locked.current)
        void refresh(ctrl.signal).catch((e) => {
          if (!ctrl.signal.aborted) setError(errorLabel(e));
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
      if (screen === "solve") goScreen("practice");
      else if (history.length > 1) history.back();
      else goScreen("home");
    });
  }, [screen]);
  async function perform(task: () => Promise<void>) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(errorLabel(e));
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
      await api(path, "PUT", {
        answer: a.answer ?? "",
        item_id: a.itemId,
        revision: draftRevision.current,
      });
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
      ids.current.delete(key);
      setSession(next);
      setError("");
      if (next.status !== "active") {
        location.hash = "result?session=" + encodeURIComponent(next.id);
        await refresh();
      }
    } catch (e) {
      setError(errorLabel(e));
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
  const jump = goScreen,
    dailyGoal = game?.daily_goal;
  const active = session?.status === "active";
  const personal = () =>
    active
      ? jump("solve")
      : void start({ mode: "personal", count: device.prefs.count });
  const live = data && {
    catalog: data.catalog,
    progress: data.progress,
    launch: start,
    personalAvailable: true,
    recommendedNode:
      data.personal_plan?.[0]?.number?.toString() ??
      Object.entries(data.progress.families)
        .filter(([, v]) => ["gap", "reopened", "practice"].includes(v.stage))
        .map(([id]) =>
          data.catalog.numbers
            .find((n) => n.families.some((f) => f.id === id))
            ?.number?.toString(),
        )
        .find(Boolean),
  };
  const arenaScreen = (
    ["league", "season", "daily", "challenges"] as NextScreen[]
  ).includes(screen);
  const targetAward = data?.awards
    .filter((a) => !a.earned && a.target > 0)
    .sort((a, b) => b.current / b.target - a.current / a.target)[0];
  const leagueName = {
    bronze: "Бронзовая лига",
    silver: "Серебряная лига",
    gold: "Золотая лига",
    diamond: "Алмазная лига",
  }[game?.league.tier ?? "bronze"];
  const obtained = data?.awards.find((a) => a.id === newAwards[0]);
  const hybridHome = hybrid.enabled && screen === "home";
  return (
    <MotionConfig
      reducedMotion={data?.preferences.motion === false ? "always" : "user"}
    >
      <div className="nx" data-preview-art={hybridHome ? "hybrid" : undefined}>
        {screen !== "solve" && (
          <header className="nx-top">
            <div>
              <a href="#home">
                <img
                  src="./bop/wordmark.png"
                  alt="bop Math"
                  width="94"
                  height="38"
                />
              </a>
              {hybridHome ? <StreakBadge days={game?.streak} /> : <span className="club-mode">Учётная запись</span>}
              <a className="nx-avatar" href="#profile" aria-label="Профиль">
                <img
                  src={
                    "./bop/" + (data?.preferences.avatar ?? "avatar") + ".webp"
                  }
                  alt=""
                  width="34"
                  height="34"
                />
              </a>
            </div>
          </header>
        )}
        <main className={"nx-main nx-screen-" + screen} aria-busy={busy}>
          {error && (
            <div className="club-error" role="alert">
              {error}{" "}
              <button onClick={() => void perform(() => refresh())}>
                Обновить
              </button>
            </div>
          )}
          {!data &&
            (!error ? (
              <p role="status">Загружаем твою практику…</p>
            ) : supportsLocal ? (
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
            ) : null)}
          {data && game && progress && dailyGoal && (
            <Suspense fallback={<p role="status">Открываем раздел…</p>}>
              {hybridHome && (
                <HybridHome
                  data={liveHybridData(data, session, device.prefs.count, busy, newAwards, recommendationChanged)}
                  go={jump}
                  onPersonal={personal}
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
                              : progress.history.length
                                ? "return"
                                : "welcome"
                          }
                        />
                        <p className="nx-practice-plan">
                          {active
                            ? session.position + " из " + session.count
                            : "Подборка по результатам ОГЭ"}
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
                      <Metric label="Цель дня" {...dailyGoal} />
                      <a href="#progress">Мой прогресс →</a>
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
                (session ? (
                  <ServerSolve
                    session={session}
                    onAction={action}
                    loadMaterial={loadMaterial}
                    refresh={refresh}
                    exit={() => jump("practice")}
                  />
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
                <section>
                  <h1>Пробники</h1>
                  <div className="club-feature">
                    <ProductIcon name="exam" size={82} />
                    <h2>Первая часть ОГЭ</h2>
                    <p>
                      Задания №1–19. Результат в первичных баллах после
                      завершения.
                    </p>
                    <Action
                      isDisabled={busy}
                      onPress={() => void start({ mode: "exam" })}
                    >
                      Начать пробник
                    </Action>
                  </div>
                </section>
              )}
              {arenaScreen && (
                <section>
                  <header className="nx-pageheading">
                    <h1>Арена</h1>
                    <ProductIcon name="arena" size={56} />
                  </header>
                  <nav className="club-links" aria-label="Разделы Арены">
                    {(["league", "daily", "challenges", "season"] as const).map(
                      (s) => (
                        <a
                          aria-current={screen === s ? "page" : undefined}
                          key={s}
                          href={"#" + s}
                        >
                          {titles[s]}
                        </a>
                      ),
                    )}
                  </nav>
                  {screen === "league" && (
                    <div className="club-feature">
                      <header className="club-league-hero">
                        <p>
                          Недельный зачёт · до{" "}
                          {new Date(
                            game.league.ends_on + "T00:00:00+03:00",
                          ).toLocaleDateString("ru-RU", {
                            day: "numeric",
                            month: "long",
                            timeZone: "Europe/Moscow",
                          })}
                        </p>
                        <h2>{leagueName}</h2>
                        <strong>
                          {game.league.xp} <small>XP за неделю</small>
                        </strong>
                        <img
                          src={
                            "./club/awards/league-" +
                            (1 + (game.league.tier_index ?? 0)) +
                            ".webp"
                          }
                          alt=""
                          width="116"
                          height="118"
                        />
                      </header>
                      {game.league.rank && (
                        <p className="club-position">
                          {game.league.rank}
                          <small>место из {game.league.participants}</small>
                        </p>
                      )}
                      {game.league.promotion_boundary != null && (
                        <p>
                          Мест в зоне повышения ·{" "}
                          {game.league.promotion_boundary}
                        </p>
                      )}
                      {game.league.entries.length ? (
                        <ol>
                          {game.league.entries.map((row) => (
                            <li key={row.name}>
                              {row.rank}. {row.name} · {row.xp} XP
                            </li>
                          ))}
                        </ol>
                      ) : (
                        <p>
                          {game.league.opted_in
                            ? "Таблица откроется, когда очки наберут три участника."
                            : "Присоединись, чтобы сравнить результат под игровым псевдонимом."}
                        </p>
                      )}
                      <Action
                        isDisabled={busy}
                        onPress={() =>
                          void preference({ ranked: !game.league.opted_in })
                        }
                      >
                        {game.league.opted_in
                          ? "Выйти из рейтинга"
                          : "Участвовать"}
                      </Action>
                    </div>
                  )}
                  {screen === "daily" && (
                    <div className="club-feature">
                      <ProductIcon name="daily" size={86} />
                      <h2>Вызов дня</h2>
                      <p>
                        Одно общее задание. Первый подход сохраняется до конца
                        дня по Москве.
                      </p>
                      {game.daily_challenge.played && (
                        <p>
                          Результат первого подхода ·{" "}
                          {Number(game.daily_challenge.correct)} / 1
                        </p>
                      )}
                      <Action
                        isDisabled={busy}
                        onPress={() => void start({ mode: "challenge" })}
                      >
                        {game.daily_challenge.played
                          ? "Попробовать снова"
                          : "Принять вызов"}
                      </Action>
                    </div>
                  )}
                  {screen === "challenges" && (
                    <div className="club-feature">
                      <ProductIcon name="challenges" size={72} />
                      <h2>Испытания</h2>
                      {game.daily_challenges.map((m, i) => (
                        <Metric
                          key={i}
                          label="Сегодня · самостоятельно"
                          {...m}
                        />
                      ))}
                      {game.weekly_challenges.map((m, i) => (
                        <Metric
                          key={i}
                          label="За неделю · исправлено ошибок"
                          {...m}
                        />
                      ))}
                    </div>
                  )}
                  {screen === "season" && (
                    <div className="club-feature">
                      <img
                        src="./club/awards/season-4.webp"
                        width="132"
                        alt="Трофей сезона"
                      />
                      <h2>Сезон {game.season.id}</h2>
                      <p>До {game.season.ends_on}</p>
                      <Metric label="Опыт сезона" {...game.season} />
                    </div>
                  )}
                </section>
              )}
              {screen === "profile" && (
                <section>
                  <header className="nx-pageheading">
                    <h1>Профиль</h1>
                    <a href="#settings">Настройки</a>
                  </header>
                  <div className="nx-profile-lead">
                    <img
                      src={"./bop/" + data.preferences.avatar + ".webp"}
                      width="100"
                      alt=""
                    />
                    <div>
                      <p>Уровень {1 + Math.floor(game.xp / 150)}</p>
                      <h2>{data.preferences.alias || "Участник клуба"}</h2>
                      <strong>{game.xp} XP</strong>
                    </div>
                  </div>
                  <Shelf
                    awards={data.awards}
                    ids={data.preferences.favorites}
                  />
                  <EventRow
                    icon="progress"
                    label="Учебный прогресс"
                    note="Типы, история и ошибки"
                    onClick={() => jump("progress")}
                  />
                  <EventRow
                    icon="awards"
                    label="Моя коллекция"
                    note="Предметы за результаты"
                    onClick={() => jump("awards")}
                  />
                  <EventRow
                    icon="exam"
                    label="Пробники"
                    note="Первая часть ОГЭ"
                    onClick={() => jump("exam")}
                  />
                </section>
              )}
              {screen === "settings" && (
                <section>
                  <h1>Настройки</h1>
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
                  <button
                    className="nx-inline"
                    aria-pressed={data.preferences.motion}
                    onClick={() =>
                      void preference({ motion: !data.preferences.motion })
                    }
                  >
                    Анимации ·{" "}
                    {data.preferences.motion ? "включены" : "выключены"}
                  </button>
                  <fieldset className="nx-goal-choices">
                    <legend>Дневная цель</legend>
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
                  replay={(id) =>
                    void start({ mode: "mistakes", record_id: id })
                  }
                />
              )}
              {screen === "awards" && (
                <Collection
                  awards={data.awards}
                  favorites={data.preferences.favorites}
                  onPin={(favorites) => preference({ favorites })}
                />
              )}
              {screen === "result" && obtained && (
                <Reveal
                  award={obtained}
                  awards={data.awards}
                  close={() => {
                    setNewAwards((q) => q.slice(1));
                    if (newAwards.length === 1) goScreen("awards");
                  }}
                />
              )}
              {screen === "studio" && <Studio />}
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
