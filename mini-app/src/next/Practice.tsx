import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import {
  ArrowRight, BookOpen, Check, ChevronDown, ChevronRight, CircleCheck, SlidersHorizontal,
  MapPin, Search, X, ProductIcon,
} from "./icons";
import { bank, recommended, type AppState } from "../store";
import { companionEntry } from "./api";
import { Sheet } from "./controls";
import type { Launch, NextScreen } from "./model";
import {
  evidenceFor, examProgressForNode, findNodes, launchPersonalPractice, masteryIds, masterySummary,
  nodeChildren, practiceContext, practiceHash, typeResultLabel,
  practiceNodes, previewCards, previewMistakes, previewMixed, projectPreview,
  storyIcons, summarizeNode, territories,
  type LivePractice, type PracticeFamily, type PracticeNode, type PracticeRequest,
} from "./practice-model";
import { examDiagnostic, examExpansionNote, examMissingNote, examStageLabel, examTypeCount, examTypeEvidence, examTypeGoal, examTypeLabel, examTypeNext, type ExamGroup } from "./exam-progress";
import "./practice.css";
import "./training-picker.css";

const routePositions = [35, 58, 65, 61, 34, 58, 39, 62, 37];
const territoryArt = { practical: "practice", algebra: "algebra", geometry: "geometry", written: "exam" } as const;
type View = "route" | "training";
type Go = (screen: NextScreen) => void;

interface Draft {
  count: number;
  selected: string[] | null;
}

interface Props {
  state: AppState;
  go: Go;
  launch: Launch;
  live?: LivePractice;
  personalCount?: number;
}

const rememberedScroll: Record<View, number> = { route: 0, training: 0 };
const countOptions = [1, 3, 5, 10];

type PickerSettings = { drafts: Record<string, Draft>; customNode: string };
const rememberedSettings = new Map<string, PickerSettings>();

function readPickerSettings(key: string): PickerSettings {
  const cached = rememberedSettings.get(key);
  if (cached) return cached;
  const settings: PickerSettings = { drafts: {}, customNode: "" };
  try {
    const raw = JSON.parse(localStorage.getItem(key) ?? "{}");
    if (typeof raw?.customNode === "string") settings.customNode = raw.customNode;
    settings.drafts = Object.fromEntries(Object.entries(raw?.drafts ?? {}).flatMap(([id, value]) => {
      const draft = value as Partial<Draft> | null;
      if (!draft || typeof draft.count !== "number" || !countOptions.includes(draft.count)) return [];
      if (draft.selected !== null && !Array.isArray(draft.selected)) return [];
      return [[id, {
        count: draft.count,
        selected: draft.selected && [...new Set(draft.selected.filter((entry) => typeof entry === "string"))],
      }]];
    }));
  } catch {
    // The picker remains usable when device storage is unavailable.
  }
  return settings;
}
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
            const examGroup = stats.status === "unavailable" ? undefined : examProgressForNode(node, progress.exam);
            return <li key={id} id={`practice-node-${id}`} style={style} className={x >= 50 ? "pp-left" : ""}>
              <button type="button" className={`pp-node pp-${stats.status}`} onClick={() => open(id)}>
                <span className="pp-pin">{node.number ?? (story ? <img src={`./club/practice/${story}.webp`} alt="" /> : <ProductIcon name="practice" size={32} />)}</span>
                <span className="pp-node-copy">
                  <strong>{node.title}</strong>
                  {examGroup && <small>{examStageLabel[examGroup.stage]}</small>}
                  {stats.total ? <span className="pp-mastery" role="img" aria-label={examGroup ? examTypeCount(examGroup.confirmed, examGroup.total) : stats.label}>
                    <span className="pp-mastery-meter" aria-hidden="true"><i style={{ width: `${100 * stats.completed / stats.total}%` }} /></span>
                    <span className="pp-mastery-count" aria-hidden="true">{stats.completed}/{stats.total}</span>
                  </span> : !examGroup && <small>{stats.label}</small>}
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
  if (progress.exam) return examDiagnostic(family.id) ? "Смешанная проверка" : examTypeLabel(progress.exam.types[family.id]);
  if (family.mathType) return typeResultLabel(progress, family.id);
  const status = evidence ? evidenceLabels[evidence.stage] ?? "В работе" : "Нет данных";
  return evidence?.practice ? `${status} · ${evidence.practice}/${evidence.target} подряд` : status;
}

function TopicChoice({ title, skills, progress, selected, written, exam, onSelect }: {
  title: string;
  skills: string[];
  progress: LivePractice["progress"];
  selected: boolean;
  written?: string;
  exam?: ExamGroup;
  onSelect: () => void;
}) {
  const writtenProgress = written ? progress.written?.[written] : undefined;
  const mastery = masterySummary(progress, skills);
  const total = exam?.total ?? (written ? writtenProgress?.first_graded ?? 0 : mastery.total);
  const completed = exam?.confirmed ?? (written ? writtenProgress?.first_full ?? 0 : mastery.confirmed);
  const examUnavailable = progress.exam && !exam && !written;
  return <button className="pp-topic-choice" type="button" aria-pressed={selected} onClick={onSelect}>
    <span className="pp-topic-mark" aria-hidden="true"><Check size={15} /></span>
    <span className="pp-topic-name"><strong>{title}</strong>{exam && <small>{examStageLabel[exam.stage]}</small>}</span>
    {examUnavailable ? <small>Нет данных</small> : <span className="pp-topic-progress" role="img" aria-label={exam ? examTypeCount(completed, total) : written
      ? `${completed} из ${total} первых работ на 2 балла`
      : `Закреплено ${completed} из ${total} навыков`}>
      <span className="pp-topic-meter"><i style={{ width: total ? `${100 * completed / total}%` : 0 }} /></span>
      <span aria-hidden="true">{completed}/{total}</span>
    </span>}
  </button>;
}

function TrainingMenu({ choices }: {
  choices: {
    personal: () => void; mistakes: () => void; mixed: () => void; custom: () => void; exam: () => void;
    personalAvailable: boolean; personalReason?: string; resumePersonal: boolean; resumeExam: boolean;
    live: boolean; mistakeCount?: number; selectedCount: number; busy: boolean;
  };
}) {
  return <div className="pp-training">
    <article className="pp-training-primary">
      <ProductIcon name="personal" size={42} />
      <div>
        <h2>Персональная тренировка</h2>
        <p>{choices.personalReason ?? "Задания по твоим результатам"}</p>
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
  const [compositionKey, setCompositionKey] = useState<string | null>(null);
  const [mixOpen, setMixOpen] = useState(false);
  const channel = !live ? "preview" : companionEntry ? "companion" : "public";
  const storageKey = "bop.practice.picker.v1." + channel;
  const [settings, setSettings] = useState(() => readPickerSettings(storageKey));
  const { drafts } = settings;
  const mixCount = drafts.mixed?.count ?? 5;
  const [modeMessage, setModeMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const pendingJump = useRef<string | null>(null);
  const pickerScroll = useRef<HTMLDivElement>(null);
  const { view, selected } = context;
  const nodes = useMemo(() => practiceNodes(live, true), [live]);
  const progress = useMemo<LivePractice["progress"]>(() => live?.progress ?? projectPreview(state), [live, state]);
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
  const masks = nodes.filter((entry) => (entry.number ?? 1) < 20 &&
    entry.families.some((family) => launchable(family, !!live)));
  const customNode = masks.find(({ id }) => id === settings.customNode)?.id ?? masks[0]?.id ?? "";
  const detail = custom ? masks.find(({ id }) => id === customNode) : node;
  const key = custom ? "custom" : node?.id ?? "";
  const draft = drafts[key] ?? { count: 5, selected: null };
  const relevant = custom ? nodes.filter((entry) => (entry.number ?? 1) < 20) : node ? [node] : [];
  const availableFamilies = relevant.flatMap((entry) => entry.families).filter((family) => launchable(family, !!live));
  const allFamilies = [...new Map(availableFamilies.map((family) => [family.id, family])).values()];
  const selectedIds = draft.selected && new Set(draft.selected);
  for (const { id, type_id, familyIds } of allFamilies) {
    if (selectedIds && type_id && familyIds?.some((member) => selectedIds.has(member))) {
      selectedIds.add(id);
    }
  }
  const activeFamilies = allFamilies.filter(({ id }) => selectedIds?.has(id) ?? !custom);
  const checked = activeFamilies.map(({ id }) => id);
  const checkedSet = new Set(checked);
  const customSelectedCount = masks.flatMap(({ families }) => families)
    .filter((family) => launchable(family, !!live) && drafts.custom?.selected?.includes(family.id)).length;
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

  function changeSettings(next: PickerSettings) {
    rememberedSettings.set(storageKey, next);
    try {
      localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      // Changes stay available in memory for this visit.
    }
    setSettings(next);
  }

  function changeDraft(next: Draft, draftKey = key) {
    changeSettings({ ...settings, drafts: { ...drafts, [draftKey]: next } });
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
        request.family_ids = activeFamilies.flatMap(({ id, familyIds, type_id }) =>
          type_id ? familyIds ?? [id] : familyIds ? [] : [id]);
        const skillIds = activeFamilies.filter((family) => family.familyIds && !family.mathType && !family.type_id).map(({ id }) => id);
        const typeIds = activeFamilies.filter((family) => family.mathType).map(({ id }) => id);
        if (skillIds.length) request.skill_ids = skillIds;
        if (typeIds.length) request.type_ids = typeIds;
      }
      run(() => live.launch(request));
      return;
    }
    const ids = [...questionIds].sort((a, b) => (bank.get(a)?.no ?? 0) - (bank.get(b)?.no ?? 0));
    launch(!node?.number && fullScene ? "scene" : "practice", ids.slice(0, availableCount), title);
  };
  const title = custom ? "Своя подборка" : node ? `${node.number ? "№" + node.number : "№1–5"} · ${node.title}` : "";
  const legacyGroups = new Map<string, PracticeFamily[]>();
  for (const family of detail?.families ?? []) {
    const group = family.group ?? "";
    const members = legacyGroups.get(group);
    if (members) members.push(family);
    else legacyGroups.set(group, [family]);
  }
  const topicGroups = detail?.topics
    ? detail.topics.map((topic) => ({
      id: topic.id,
      title: topic.title,
      families: detail.families.filter((family) => (topic.types ?? topic.skills).some(({ id }) => id === family.id)),
    }))
    : [...legacyGroups].map(([title, families]) => ({ id: title, title, families }));
  const compositionOpen = compositionKey === key;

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
        <p className="pp-map-legend"><span>{progress.exam ? "Закреплено типов" : "Закреплено навыков"}</span><span className="pp-legend-branch">Персональная</span></p>
        <div className="pp-map">
          {territories.map((territory) => <MapTerritory key={territory.id} territory={territory} nodes={nodeChildren(nodes, territory)} progress={progress} open={(id) => changeContext({ view, selected: id })} recommend={recommendedNode} personal={personal} resumePersonal={resumePersonal} busy={busy} live={!!live} />)}
        </div>
        <p className="pp-map-end"><CircleCheck size={19}/> Все номера ОГЭ</p>
      </>}
    </> : <TrainingMenu choices={{
      personal, personalAvailable, personalReason: live?.personalReason, resumePersonal, mistakeCount, busy, live: !!live,
      resumeExam: (live ? live.activeMode : state.active?.mode) === "exam",
      selectedCount: customSelectedCount,
      mixed: () => setMixOpen(true),
      mistakes: () => {
        if (mistakeCount === 0) setModeMessage("В журнале пока нет заданий для повторения.");
        else if (live) run(() => live.launch({ mode: "mistakes" }));
        else launch("mistakes", previewMistakeIds.slice(0, 5), "Работа над ошибками");
      },
      custom: () => setCustom(true),
      exam: () => go("exam"),
    }} />}
    {modeMessage && !node && !custom && <p className="pp-message" role="status">{modeMessage}</p>}
    <Sheet title="Смешанная тренировка" open={mixOpen} onOpenChange={setMixOpen}>
      <div className="pp-mix">
        <ProductIcon name="mixed" size={68} />
        <p>Подборка из разных номеров ОГЭ</p>
        <div role="group" aria-label="Количество заданий" className="pp-mix-count">
          {countOptions.map((count) => <button key={count} type="button" aria-pressed={count === mixCount} onClick={() => changeDraft({ count, selected: null }, "mixed")}>{count}</button>)}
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
        <div className="pp-details-scroll" ref={pickerScroll}>
          {custom && <label className="pp-topic-select">Номер или сюжет
            <span>
              <select value={customNode} onChange={(event) => {
                changeSettings({ ...settings, customNode: event.currentTarget.value });
              }}>
                {masks.map(({ id, number, title }) => <option key={id} value={id}>{number ? "№" + number : "№1–5"} · {title}</option>)}
              </select>
              <ChevronDown size={18} />
            </span>
          </label>}
          {!custom && !compositionOpen && !!shownFamilies.length && <div className="pp-topic-list" role="group" aria-label="Учебные темы">
            <TopicChoice title={node?.number ? "Весь номер" : "Весь сюжет"}
              skills={detail ? masteryIds(detail) : []} progress={progress} selected={draft.selected === null}
              exam={node && examProgressForNode(node, progress.exam)}
              written={node && (node.number ?? 0) >= 20 ? node.id : undefined}
              onSelect={() => changeDraft({ ...draft, selected: null })} />
            {topicGroups.map(({ id, title, families }) => {
              const members = families.filter((family) => launchable(family, !!live));
              if (!members.length) return null;
              const selectedTopic = draft.selected !== null && checked.length === members.length &&
                members.every(({ id: memberId }) => checkedSet.has(memberId));
              return <TopicChoice key={id} title={title} skills={detail?.topics
                  ? masteryIds(detail, id) : members.map(({ id }) => id)} progress={progress} selected={selectedTopic}
                exam={progress.exam?.topics[id]}
                onSelect={() => changeDraft({ ...draft, selected: members.map(({ id: memberId }) => memberId) })} />;
            })}
          </div>}
          {node && <div className="pp-picker-tools">
            {!!detail?.families.length && <button type="button" aria-expanded={compositionOpen} aria-controls="pp-composition"
              onClick={() => {
                setCompositionKey(compositionOpen ? null : key);
                if (pickerScroll.current) pickerScroll.current.scrollTop = 0;
              }}>
              <SlidersHorizontal size={17} /> Настроить состав
              {draft.selected !== null && <span className="pp-picker-selection">{activeFamilies.length}</span>}
              <ChevronDown className="pp-picker-chevron" size={16} />
            </button>}
            <button type="button" onClick={() => {
              window.location.hash = "progress?node=" + encodeURIComponent(node.id);
            }}><BookOpen size={16} /> Прогресс</button>
          </div>}
          {detail && <div id="pp-composition" hidden={!custom && !compositionOpen}>
            <fieldset className="pp-families">
              <legend className="pp-picker-visually-hidden">Состав тренировки</legend>
              {!!shownFamilies.length && <div className="pp-select-actions">
                <span>Выбрано: {activeFamilies.length}</span>
                <button type="button" disabled={custom && checked.length >= 50 && !allShownChecked} onClick={() => {
                  const next = new Set(checked);
                  for (const { id } of shownFamilies) {
                    if (allShownChecked) next.delete(id);
                    else if (!custom || next.size < 50) next.add(id);
                  }
                  changeDraft({ ...draft, selected: [...next] });
                }}>{allShownChecked ? "Снять выбор" : "Выбрать все"}</button>
              </div>}
              {topicGroups.map(({ id, title, families }) => <div key={id} className="pp-family-group">
                {title && <h3>{title}</h3>}
                {families.map((family) => {
                  const enabled = launchable(family, !!live);
                  const examType = enabled ? progress.exam?.types[family.id] : undefined;
                  const started = examType && examType.stage !== "unchecked";
                  const firstChoice = examType && !started && checked.length === 1 && checkedSet.has(family.id);
                  const next = started && examTypeNext(examType);
                  const missing = started && examMissingNote(examType);
                  const limitReached = custom && checked.length >= 50 && !checkedSet.has(family.id);
                  return <label key={family.id} className="pp-family">
                    <input type="checkbox" disabled={!enabled || limitReached} checked={checkedSet.has(family.id)} onChange={(event) => {
                      const value = new Set(checked);
                      if (event.currentTarget.checked) value.add(family.id);
                      else value.delete(family.id);
                      changeDraft({ ...draft, selected: [...value] });
                    }} />
                    <span className="pp-family-mark" aria-hidden="true"><Check size={14} /></span>
                    <span><strong>{family.number && !detail.number ? `№${family.number} · ` : ""}{family.title}</strong>
                      <small>{detailLabel(family, detail, !!live, progress)}</small>
                      {started && examType.stage !== "confirmed" && <small>{examTypeEvidence(examType)}</small>}
                      {examType?.expanded && <small>{examExpansionNote}</small>}
                      {next && <small>{next}</small>}
                      {missing && <small>{missing}</small>}
                      {firstChoice && <small>{examTypeGoal(examType)}</small>}
                      {firstChoice && examType.missing.length > 0 && <small>Проверь разные действия: {examType.missing.join(", ")}.</small>}
                    </span>
                  </label>;
                })}
              </div>)}
            </fieldset>
          </div>}
          {live && (node?.number ?? 0) >= 20 && <p className="pp-picker-note">Письменное решение оценивается по шкале задания. XP за него не начисляется.</p>}
        </div>
        {allFamilies.length > 0 ? <div className="pp-detail-footer">
          <div className="pp-count-group" role="group" aria-label="Количество заданий">
            <span aria-hidden="true">Заданий</span>
            <div className="pp-count-segments">
              {countOptions.map((count) => <button key={count} type="button" aria-pressed={count === draft.count}
                onClick={() => changeDraft({ ...draft, count })}>{count}</button>)}
            </div>
          </div>
          <button className="pp-main-action" type="button" onClick={practice}
            disabled={!activeFamilies.length || !availableCount || busy}>Начать <ArrowRight size={18} /></button>
          {!live && availableCount < draft.count && availableCount > 0 && <small>Доступно заданий: {availableCount}</small>}
        </div> : <p className="pp-message">Для этой темы здесь пока нет доступных заданий.</p>}
        {modeMessage && (node || custom) && <p className="pp-message" role="status">{modeMessage}</p>}
      </div>
    </Sheet>
  </div>;
}
