import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import {
  ArrowRight, BookOpen, ChevronRight, CircleCheck,
  MapPin, Search, X, ProductIcon,
} from "./icons";
import { bank, recommended, type AppState } from "../store";
import { Sheet } from "./controls";
import type { Launch, NextScreen } from "./model";
import {
  evidenceFor, findNodes, launchPersonalPractice, nodeChildren, practiceContext, practiceHash,
  practiceNodes, previewCards, previewMistakes, previewMixed, projectPreview,
  storyIcons, summarizeNode, territories,
  type LivePractice, type PracticeFamily, type PracticeLevel, type PracticeNode, type PracticeRequest,
} from "./practice-model";
import "./practice.css";

const routePositions = [35, 58, 65, 61, 34, 58, 39, 62, 37];
const territoryArt = { practical: "practice", algebra: "algebra", geometry: "geometry", written: "exam" } as const;
type View = "route" | "training";
type Go = (screen: NextScreen) => void;

interface Draft {
  count: number;
  selected: string[] | null;
  level?: PracticeLevel;
}

interface Props {
  state: AppState;
  go: Go;
  launch: Launch;
  live?: LivePractice;
  personalCount?: number;
}

const rememberedScroll: Record<View, number> = { route: 0, training: 0 };
const drafts: Record<string, Draft> = {};
let rememberedCustomNode = "";
const countOptions = [1, 3, 5, 10];
const evidenceLabels: Record<string, string> = {
  unchecked: "Нет данных", check: "Нужно проверить", gap: "Нужно потренировать",
  practice: "Закрепляется", confirmed: "Закреплено", reopened: "Нужно потренировать",
};

function initialContext() {
  const context = practiceContext(window.location.hash);
  return { view: (context.training ? "training" : "route") as View, selected: context.node };
}

function routePath(map: HTMLElement) {
  const bounds = map.getBoundingClientRect();
  const middle = bounds.width / 2;
  const points = [{ x: middle, y: 0 }];
  for (const pin of map.querySelectorAll(".pp-pin, .pp-personal-node")) {
    const box = pin.getBoundingClientRect();
    points.push({ x: box.left + box.width / 2 - bounds.left, y: box.top + box.height / 2 - bounds.top });
  }
  points.push({ x: middle, y: bounds.height });
  let path = `M ${middle} 0`;
  for (let index = 1; index < points.length; index++) {
    const previous = points[index - 1];
    const point = points[index];
    const midpoint = (previous.y + point.y) / 2;
    path += ` C ${previous.x} ${midpoint}, ${point.x} ${midpoint}, ${point.x} ${point.y}`;
  }
  return path;
}

function MapTerritory({
  territory, nodes, progress, open, recommend, personal, resumePersonal, busy, live,
}: {
  territory: (typeof territories)[number];
  nodes: PracticeNode[];
  progress: LivePractice["progress"];
  open: (id: string) => void;
  recommend?: string;
  personal: () => void;
  resumePersonal: boolean;
  busy: boolean;
  live: boolean;
}) {
  const mapRef = useRef<HTMLDivElement>(null);
  const [path, setPath] = useState("");

  useLayoutEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const measure = () => setPath(routePath(map));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(map);
    // A row can move other pins even if the total height remains the same.
    for (const row of map.querySelectorAll("li")) observer.observe(row);
    return () => observer.disconnect();
  }, [nodes, recommend]);
  return (
    <section className={`pp-territory pp-${territory.id}`} id={`practice-${territory.id}`} aria-labelledby={`pp-title-${territory.id}`}>
      <header className="pp-territory-head">
        <ProductIcon name={territoryArt[territory.id]} size={46} />
        <h2 id={`pp-title-${territory.id}`}>{territory.title}</h2>
        <span>№{territory.range}</span>
      </header>
      <div className="pp-path" ref={mapRef}>
        <svg className="pp-track" aria-hidden="true">
          <path className="pp-track-base" d={path} vectorEffect="non-scaling-stroke" />
          <path className="pp-track-markers" d={path} vectorEffect="non-scaling-stroke" />
        </svg>
        <ol>
          {nodes.map((node, index) => {
            const { id } = node;
            const x = routePositions[index % routePositions.length];
            const style = { "--point": x + "%" } as CSSProperties;
            const stats = !live && node.families.some(({ available }) => available) &&
              !node.families.some((family) => launchable(family, false))
              ? { status: "unavailable", label: "Доступно в боте" }
              : summarizeNode(node, progress);
            const story = storyIcons[id as keyof typeof storyIcons];
            const recommendation = id === recommend;
            return <li key={id} id={`practice-node-${id}`} style={style} className={x >= 50 ? "pp-left" : ""}>
              <button type="button" className={`pp-node pp-${stats.status}`} onClick={() => open(id)}>
                <span className="pp-pin">{node.number ?? (story ? <img src={`./club/practice/${story}.webp`} alt="" /> : <ProductIcon name="practice" size={32} />)}</span>
                <span className="pp-node-copy">
                  <strong>{node.title}</strong>
                  {stats.total ? <span className="pp-mastery" role="img" aria-label={stats.label}>
                    <span className="pp-mastery-meter" aria-hidden="true"><i style={{ width: `${100 * stats.completed / stats.total}%` }} /></span>
                    <span className="pp-mastery-count" aria-hidden="true">{stats.completed}/{stats.total}</span>
                  </span> : <small>{stats.label}</small>}
                </span>
              </button>
              {recommendation && <div id="practice-personal" className="pp-personal-branch">
                <button type="button" className="pp-personal-node" onClick={personal} disabled={busy} aria-label={resumePersonal ? "Продолжить персональную тренировку" : "Начать персональную тренировку"}>
                  <ProductIcon name="personal" size={27} />
                  <span>{resumePersonal ? "Продолжить персональную тренировку" : "Персональная тренировка"}</span>
                </button>
              </div>}
            </li>;
          })}
        </ol>
      </div>
    </section>
  );
}

function launchable(family: PracticeFamily, live: boolean) {
  return family.available && (live || previewCards(family).length > 0);
}

function detailLabel(family: PracticeFamily, node: PracticeNode | undefined, live: boolean, progress: LivePractice["progress"]) {
  const evidence = evidenceFor(progress, family.id);
  const unavailable = !family.available
    ? family.published ? "Недоступно в Mini App" : "В подготовке"
    : !live && !previewCards(family).length ? "Доступно в боте" : "";
  if (node?.number && node.number >= 20) {
    const written = progress.written?.[node.id]?.subtypes?.find((row) =>
      (row.subtype_id ?? row.id) === family.id || row.title === family.title);
    const grade = written?.first_graded ? `${written.first_full}/${written.first_graded} первых работ на 2 балла` : "";
    return [grade, unavailable, live && evidence?.stage === "check" ? "Стоит повторить" : ""]
      .filter(Boolean).join(" · ") || "Нет оценённых работ";
  }
  if (unavailable) return unavailable;
  const status = evidence ? evidenceLabels[evidence.stage] ?? "В работе" : "Нет данных";
  return evidence?.practice ? `${status} · ${evidence.practice}/${evidence.target} подряд` : status;
}

function TrainingMenu({ choices }: {
  choices: {
    personal: () => void; mistakes: () => void; mixed: () => void; custom: () => void; exam: () => void;
    personalAvailable: boolean; resumePersonal: boolean; resumeExam: boolean;
    live: boolean; mistakeCount?: number; selectedCount: number; busy: boolean;
  };
}) {
  return <div className="pp-training">
    <article className="pp-training-primary">
      <ProductIcon name="personal" size={42} />
      <div>
        <h2>Персональная тренировка</h2>
        <p>Задания по твоим результатам</p>
        <button type="button" className="pp-main-action" onClick={choices.personal} disabled={!choices.personalAvailable || choices.busy}>
          {choices.resumePersonal ? "Продолжить" : "Начать"} <ArrowRight size={19} />
        </button>
        {!choices.personalAvailable && <small>Подбор отключён в настройках</small>}
      </div>
      <img className="pp-training-bop" src="./club/poses/notebook.webp" alt="" />
    </article>
    <div className="pp-mode-grid">
      {([
        ["errors", "Работа над ошибками", choices.mistakeCount === 0 ? "Пока нет заданий" : choices.live ? "Повтор без XP" : "", choices.mistakeCount || undefined, choices.mistakes],
        ["mixed", "Смешанная", "Разные номера ОГЭ", undefined, choices.mixed],
        ["custom", "Своя подборка", choices.selectedCount ? "Выбрано типов" : "Выбери типы", choices.selectedCount || undefined, choices.custom],
        ["exam", "Пробники", choices.resumeExam ? "Есть незавершённый" : "Экзамен", undefined, choices.exam],
      ] as const).map(([icon, title, caption, metric, choose]) => (
        <button key={icon} className={`pp-mode-${icon}`} type="button" onClick={choose} disabled={choices.busy}>
          <ProductIcon name={icon} size={49} />
          {metric !== undefined && <span className="pp-mode-count">{metric}</span>}
          <span className="pp-mode-copy"><strong>{title}</strong>{caption && <small>{caption}</small>}</span>
        </button>
      ))}
    </div>
  </div>;
}

export default function Practice({ state, go, launch, live, personalCount = 3 }: Props) {
  const [context, setContext] = useState(initialContext);
  const [search, setSearch] = useState("");
  const [jumpOpen, setJumpOpen] = useState(false);
  const [custom, setCustom] = useState(false);
  const [mixOpen, setMixOpen] = useState(false);
  const [mixCount, setMixCount] = useState(5);
  const [customNode, setCustomNode] = useState(rememberedCustomNode);
  const [modeMessage, setModeMessage] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const pendingJump = useRef<string | null>(null);
  const { view, selected } = context;
  const nodes = useMemo(() => practiceNodes(live), [live]);
  const progress = useMemo(() => live?.progress ?? projectPreview(state), [live, state]);
  const personalAvailable = live?.personalAvailable !== false;
  const motionEnabled = live?.motion ?? state.prefs.motion;
  const recommendedCard = live ? undefined : bank.get(recommended(state, 1)[0]);
  const suggested = live ? live.recommendedNode : recommendedCard?.no && recommendedCard.no > 5
    ? String(recommendedCard.no) : nodes.find(({ families }) => families.some((family) => previewCards(family).includes(recommendedCard?.id ?? "")))?.id;
  const recommendedNode = personalAvailable
    ? nodes.find((node) => node.id === suggested)?.id ?? nodes.find((node) => node.families.some((family) => launchable(family, !!live)))?.id
    : undefined;
  const resumePersonal = live ? live.activeMode === "personal" : state.active?.mode === "practice" && state.active.title === "Тренировка с Бопом";
  const node = nodes.find(({ id }) => id === selected);
  const detail = custom ? nodes.find(({ id }) => id === customNode) : node;
  const key = custom ? "custom" : node?.id ?? "";
  const draft = drafts[key] ?? { count: 5, selected: null };
  const relevant = custom ? nodes.filter((entry) => (entry.number ?? 1) < 20) : node ? [node] : [];
  const allFamilies = relevant.flatMap((entry) => entry.families).filter((family) => launchable(family, !!live));
  const checked = draft.selected ?? (custom ? [] : allFamilies.map(({ id }) => id));
  const checkedSet = new Set(checked);
  const levelFamilies = draft.level && !custom ? node?.levels?.[draft.level] : undefined;
  const activeFamilies = allFamilies.filter(({ id, familyIds }) =>
    checkedSet.has(id) && (!levelFamilies || familyIds?.some((family) => levelFamilies.includes(family))),
  );
  const shownFamilies = detail?.families.filter((family) => launchable(family, !!live)) ?? [];
  const allShownChecked = shownFamilies.length > 0 && shownFamilies.every(({ id }) => checkedSet.has(id));
  const questionIds = activeFamilies.flatMap(previewCards);
  const fullScene = !!node && !node.number && activeFamilies.length === allFamilies.length && draft.count === 5;
  const availableCount = live ? draft.count : Math.min(draft.count, questionIds.length);
  const results = findNodes(nodes, search);

  useEffect(() => {
    const onHash = () => {
      if (/^#(?:practice|catalog)(?:\?|$)/.test(window.location.hash)) setContext(initialContext());
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const searching = view === "route" && Boolean(search.trim());
  useLayoutEffect(() => {
    const controller = new AbortController();
    const jumping = Boolean(pendingJump.current);
    const frame = requestAnimationFrame(() => {
      if (searching) return;
      if (!jumping) window.scrollTo(0, rememberedScroll[view]);
      window.addEventListener("scroll", () => {
        if (document.querySelector(".pp-practice") && /^#(?:practice|catalog)(?:\?|$)/.test(window.location.hash))
          rememberedScroll[view] = window.scrollY;
      }, { passive: true, signal: controller.signal });
    });
    return () => { controller.abort(); cancelAnimationFrame(frame); };
  }, [view, searching]);

  function changeContext(next: { view: View; selected: string | null }) {
    if (!searching) rememberedScroll[view] = window.scrollY;
    setContext(next);
    window.history.replaceState(window.history.state, "", practiceHash(next.selected ?? undefined, next.view === "training" ? "training" : undefined));
  }

  function run(action: () => void | Promise<void>) {
    if (busy) return;
    setModeMessage("");
    setBusy(true);
    void Promise.resolve().then(action).catch(() => {
      setModeMessage("Не удалось начать. Попробуй ещё раз.");
    }).finally(() => setBusy(false));
  }

  function changeDraft(next: Draft) {
    drafts[key] = next;
    setRevision(revision + 1);
  }

  function jump(id: string) {
    pendingJump.current = id;
    setJumpOpen(false);
    setSearch("");
    requestAnimationFrame(() => {
      const element = document.getElementById(`practice-${id}`);
      const motion = motionEnabled && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      element?.querySelector("button")?.focus({ preventScroll: true });
      if (element) {
        const margin = Number.parseFloat(getComputedStyle(element).scrollMarginBlockStart) || 0;
        const top = window.scrollY + element.getBoundingClientRect().top - margin;
        window.scrollTo({ top, behavior: motion ? "smooth" : "instant" });
      }
      pendingJump.current = null;
    });
  }

  const personal = () => run(() => launchPersonalPractice(state, go, launch, personalCount, live));
  const previewMistakeIds = live ? [] : previewMistakes(state, Infinity);
  const mistakeCount = live ? live.mistakeCount : previewMistakeIds.length;
  const practice = () => {
    const title = custom ? "Своя подборка" : node?.title ?? "Практика";
    if (live) {
      const mode = custom ? "custom" : !node?.number && fullScene ? "scenario" : (node?.number ?? 0) >= 20 ? "written" : !node?.number ? "custom" : "number";
      const request: PracticeRequest = { mode, count: availableCount };
      if (mode === "scenario") request.scenario_id = node?.id;
      else {
        request.number = node?.number;
        if (node && !node.number) request.scenario_id = node.id;
        request.family_ids = activeFamilies.filter((family) => !family.familyIds).map(({ id }) => id);
        const skillIds = activeFamilies.filter((family) => family.familyIds).map(({ id }) => id);
        if (skillIds.length) request.skill_ids = skillIds;
        if (levelFamilies) request.level = draft.level;
      }
      run(() => live.launch(request));
      return;
    }
    const ids = [...questionIds].sort((a, b) => (bank.get(a)?.no ?? 0) - (bank.get(b)?.no ?? 0));
    launch(!node?.number && fullScene ? "scene" : "practice", ids.slice(0, availableCount), title);
  };
  const title = custom ? "Своя подборка" : node ? `${node.number ? "№" + node.number : "№1–5"} · ${node.title}` : "";
  const selectedGroups = new Map<string, PracticeFamily[]>();
  for (const family of detail?.families ?? []) {
    const group = family.group ?? "";
    if (!selectedGroups.has(group)) selectedGroups.set(group, []);
    selectedGroups.get(group)?.push(family);
  }
  const masks = custom ? nodes.filter((entry) => (entry.number ?? 1) < 20).filter((entry) => entry.families.some((family) => launchable(family, !!live))) : [];

  return <div className="pp-practice" data-motion={motionEnabled ? "on" : "off"}>
      <h1>Практика</h1>
    <div className="pp-sticky">
      <div className="pp-view" role="group" aria-label="Раздел практики">
        <button type="button" aria-pressed={view === "route"} onClick={() => changeContext({ view: "route", selected: null })}>Маршрут</button>
        <button type="button" aria-pressed={view === "training"} onClick={() => changeContext({ view: "training", selected: null })}>Тренировки</button>
      </div>
      {view === "route" && <>
      <div className="pp-route-tools">
        <label className="pp-search"><Search size={18} /><input type="search" aria-label="Номер, сюжет или тема" placeholder="Номер, сюжет или тема" value={search} onChange={(event) => setSearch(event.currentTarget.value)} />
          {search && <button type="button" aria-label="Очистить поиск" onClick={() => setSearch("")}><X size={16} /></button>}
        </label>
        <button type="button" className="pp-jump-button" aria-expanded={jumpOpen} aria-controls="pp-jump-menu" onClick={() => setJumpOpen(!jumpOpen)} aria-label="Перейти к разделу или номеру"><MapPin size={19}/><span>Перейти</span></button>
      </div>
      {jumpOpen && <div className="pp-jump" id="pp-jump-menu">
        {territories.map((territory) => <button key={territory.id} type="button" onClick={() => jump(territory.id)}>№{territory.range} · {territory.title}</button>)}
        {recommendedNode && <button type="button" onClick={() => jump("personal")}>Персональная тренировка</button>}
        <label>К номеру <select value="" onChange={(event) => {
          const id = event.currentTarget.value;
          if (!id) return;
          if (id === "practical") jump(id);
          else jump(`node-${id}`);
        }}><option value="">Выбери номер</option><option value="practical">№1–5 · Сюжеты</option>
          {nodes.filter(({ number }) => number).map(({ id, title }) => <option key={id} value={id}>№{id} · {title}</option>)}
        </select></label>
      </div>}
      </>}
    </div>
    {view === "route" ? <>
      {searching ? <section className="pp-search-results" aria-label="Результаты поиска">
        {results.length ? results.map((entry) => <button type="button" key={entry.id} onClick={() => changeContext({ view, selected: entry.id })}>
          <span>{entry.number ? "№" + entry.number : "№1–5"}</span><strong>{entry.title}</strong><ChevronRight size={18}/>
        </button>) : <p role="status">Таких тем нет. Попробуй другой запрос.</p>}
      </section> : <>
        <p className="pp-map-legend"><span>{live?.catalog.numbers.some((entry) => entry.topics) ? "Закреплено навыков" : "Закреплено / всего типов"}</span><span className="pp-legend-branch">Персональная</span></p>
        <div className="pp-map">
          {territories.map((territory) => <MapTerritory key={territory.id} territory={territory} nodes={nodeChildren(nodes, territory)} progress={progress} open={(id) => changeContext({ view, selected: id })} recommend={recommendedNode} personal={personal} resumePersonal={resumePersonal} busy={busy} live={!!live} />)}
        </div>
        <p className="pp-map-end"><CircleCheck size={19}/> Все номера ОГЭ</p>
      </>}
    </> : <TrainingMenu choices={{
      personal, personalAvailable, resumePersonal, mistakeCount, busy, live: !!live,
      resumeExam: (live ? live.activeMode : state.active?.mode) === "exam",
      selectedCount: drafts.custom?.selected?.length ?? 0,
      mixed: () => setMixOpen(true),
      mistakes: () => {
        if (mistakeCount === 0) setModeMessage("В журнале пока нет заданий для повторения.");
        else if (live) run(() => live.launch({ mode: "mistakes" }));
        else launch("mistakes", previewMistakeIds.slice(0, 5), "Работа над ошибками");
      },
      custom: () => {
        setCustom(true);
        setCustomNode(customNode || nodes.find((entry) => (entry.number ?? 1) < 20 && entry.families.some((family) => launchable(family, !!live)))?.id || "");
      },
      exam: () => go("exam"),
    }} />}
    {modeMessage && !node && !custom && <p className="pp-message" role="status">{modeMessage}</p>}
    <Sheet title="Смешанная тренировка" open={mixOpen} onOpenChange={setMixOpen}>
      <div className="pp-mix">
        <ProductIcon name="mixed" size={68} />
        <p>Подборка из разных номеров ОГЭ</p>
        <div role="group" aria-label="Количество заданий" className="pp-mix-count">
          {countOptions.map((count) => <button key={count} type="button" aria-pressed={count === mixCount} onClick={() => setMixCount(count)}>{count}</button>)}
        </div>
        <button className="pp-main-action" type="button" disabled={busy} onClick={() => {
          setMixOpen(false);
          if (live) run(() => live.launch({ mode: "mixed", count: mixCount }));
          else launch("mixed", previewMixed(state, mixCount), "Смешанная тренировка");
        }}>Начать <ArrowRight size={18} /></button>
      </div>
    </Sheet>
    <Sheet title={title} open={!!node || custom} onOpenChange={(open) => {
      if (open) return;
      if (custom) setCustom(false);
      if (node) changeContext({ view, selected: null });
      setModeMessage("");
    }}>
      <div className="pp-details">
        <div className="pp-details-scroll">
        {node && <div className="pp-details-intro">
          <span>{summarizeNode(node, progress).label}</span>
          <button type="button" onClick={() => {
            window.location.hash = "progress?node=" + encodeURIComponent(node.id);
          }}><BookOpen size={16}/> Прогресс</button>
        </div>}
        {custom && <label className="pp-topic-select">Номер или сюжет
          <select value={customNode} onChange={(event) => {
            rememberedCustomNode = event.currentTarget.value;
            setCustomNode(rememberedCustomNode);
          }}>
            {masks.map(({ id, number, title }) => <option key={id} value={id}>{number ? "№" + number : "№1–5"} · {title}</option>)}
          </select>
        </label>}
        {live && (node?.number ?? 0) >= 20 && <p>Письменное решение оценивается отдельно, по шкале задания. XP за него не начисляется.</p>}
        {detail?.topics ? <fieldset className="pp-families">
          <legend>Учебные темы</legend>
          {!custom && <button className="pp-topic-all" type="button" onClick={() =>
            changeDraft({ count: draft.count, selected: null })
          }>Весь номер</button>}
          {detail.topics.map((topic) => {
            const members = shownFamilies.filter((family) =>
              topic.skills.some(({ id }) => id === family.id),
            );
            const mastered = members.filter(({ id }) => evidenceFor(progress, id)?.stage === "confirmed").length;
            const selectedCount = members.filter(({ id }) => checkedSet.has(id)).length;
            const selectedTopic = selectedCount === members.length
              && (custom || checked.length === members.length);
            return <div key={topic.id} className="pp-family-group pp-skill-topic">
              <button className="pp-topic-choice" type="button" aria-pressed={selectedTopic}
                onClick={() => {
                  const next = new Set(custom ? checked : []);
                  for (const { id } of members) {
                    if (custom && selectedTopic) next.delete(id);
                    else if (next.size < 50) next.add(id);
                  }
                  changeDraft({ count: draft.count, selected: [...next] });
                }}>
                <strong>{topic.title}</strong><small>Закреплено {mastered} из {members.length}</small>
              </button>
              <details>
                <summary>Навыки</summary>
                {members.map((family) => <label key={family.id} className="pp-family">
                <input type="checkbox" checked={checkedSet.has(family.id)}
                  disabled={custom && checked.length >= 50 && !checkedSet.has(family.id)}
                  onChange={(event) => {
                    const value = new Set(checked);
                    if (event.currentTarget.checked) value.add(family.id);
                    else value.delete(family.id);
                    changeDraft({ ...draft, selected: [...value] });
                  }} />
                <span><strong>{family.title}</strong><small>{detailLabel(family, detail, !!live, progress)}</small></span>
                </label>)}
              </details>
            </div>;
          })}
        </fieldset> : detail && <fieldset className="pp-families">
          <legend>Типы заданий</legend>
          {!!shownFamilies.length && <div className="pp-select-actions">
            <span>Выбрано типов: {activeFamilies.length}</span>
            <button type="button" disabled={custom && activeFamilies.length >= 50 && !allShownChecked} onClick={() => {
              const next = new Set(checked);
              for (const { id } of shownFamilies) {
                if (allShownChecked) next.delete(id);
                else if (!custom || next.size < 50) next.add(id);
              }
              changeDraft({ ...draft, selected: [...next] });
            }}>{allShownChecked ? "Снять выбор" : "Выбрать все"}</button>
          </div>}
          {[...selectedGroups].map(([group, families]) => <div key={group} className="pp-family-group">
            {group && <h3>{group}</h3>}
            {families.map((family) => {
            const enabled = launchable(family, !!live);
            const limitReached = custom && activeFamilies.length >= 50 && !checkedSet.has(family.id);
              return <label key={family.id} className="pp-family">
                <input type="checkbox" disabled={!enabled || limitReached} checked={checkedSet.has(family.id)} onChange={(event) => {
                  const value = new Set(checked);
                  if (event.currentTarget.checked) value.add(family.id);
                  else value.delete(family.id);
                  changeDraft({ ...draft, selected: [...value] });
                }} />
                <span><strong>{family.number && !detail.number ? `№${family.number} · ` : ""}{family.title}</strong>
                  <small>{detailLabel(family, detail, !!live, progress)}</small>
                </span>
              </label>;
            })}
          </div>)}
        </fieldset>}
        </div>
        {allFamilies.length > 0 ? <div className="pp-detail-footer">
          {custom && activeFamilies.length >= 50 && <small>Выбрано 50 типов</small>}
          {!custom && node?.levels && <label>Уровень квадратных неравенств
            <select value={draft.level ?? ""} onChange={(event) => {
              const level = (event.currentTarget.value || undefined) as PracticeLevel | undefined;
              const compatible = !level || allFamilies.some(({ id, familyIds }) =>
                checkedSet.has(id) && familyIds?.some((family) => node.levels?.[level].includes(family)),
              );
              changeDraft({ ...draft, level, selected: compatible ? draft.selected : null });
            }}>
              <option value="">Любой</option>
              <option value="basic">Базовый</option>
              <option value="intermediate">Средний</option>
              <option value="advanced">Продвинутый</option>
            </select>
          </label>}
          <label>Заданий
            <select aria-label="Заданий" value={draft.count} onChange={(event) => changeDraft({ ...draft, count: Number(event.currentTarget.value) })}>
              {countOptions.map((count) => <option value={count} key={count}>{count}</option>)}
            </select>
          </label>
          {!live && availableCount < draft.count && availableCount > 0 && <small>В этой версии доступно: {availableCount}</small>}
          <button className="pp-main-action" type="button" onClick={practice} disabled={!activeFamilies.length || !availableCount || busy}>Начать <ArrowRight size={18} /></button>
        </div> : <p className="pp-message">Для этой темы здесь пока нет доступных заданий.</p>}
        {modeMessage && (node || custom) && <p className="pp-message" role="status">{modeMessage}</p>}
      </div>
    </Sheet>
  </div>;
}
