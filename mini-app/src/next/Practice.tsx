import { useEffect, useMemo, useState, type CSSProperties } from "react";
import {
  ArrowRight, BookOpen, ChevronRight, CircleCheck,
  CircleDot, Compass, Dice5, DoorOpen, House, MapPin, PencilRuler, PenLine,
  ScrollText, Search, Signal, Flame, X, ProductIcon,
} from "./icons";
import { bank, recommended, type AppState } from "../store";
import { Sheet } from "./controls";
import type { Launch, NextScreen } from "./model";
import {
  findNodes, launchPersonalPractice, nodeChildren, practiceContext, practiceHash,
  practiceNodes, previewCards, previewMistakes, previewMixed, projectPreview,
  storyIcons, summarizeNode, territories,
  type LivePractice, type PracticeFamily, type PracticeNode, type PracticeRequest,
} from "./practice-model";
import "./practice.css";

const graphics = {
  compass: Compass, dice: Dice5, ruler: PencilRuler, pen: PenLine,
  tyre: CircleDot, floor: DoorOpen, signal: Signal, paper: ScrollText, garden: House,
  stove: Flame,
};
const routePositions = [26, 48, 69, 50, 30, 55, 39, 68, 51];
const islandAccents = { practical: "home", algebra: "algebra", geometry: "geometry", written: "exam" } as const;
const nodeGap = 60;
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

function TerritoryArt({ kind }: { kind: keyof typeof graphics }) {
  const Icon = graphics[kind];
  return <div className="pp-island" aria-hidden="true">
    <i /><i /><i />
    {kind === "ruler" ? <ProductIcon name="geometry" size={40} /> :
      kind === "dice" ? <ProductIcon name="algebra" size={40} /> : <Icon size={34} />}
  </div>;
}

function pathFor(length: number) {
  let path = `M50 0 C50 8 ${routePositions[0]} 11 ${routePositions[0]} 30`;
  for (let index = 1; index < length; index++) {
    const previous = routePositions[(index - 1) % routePositions.length];
    const current = routePositions[index % routePositions.length];
    const y = index * nodeGap + 30;
    path += ` C${previous} ${y - 24} ${current} ${y - 36} ${current} ${y}`;
  }
  const last = routePositions[(length - 1) % routePositions.length];
  const end = length * nodeGap;
  return path + ` C${last} ${end - 15} 50 ${end - 10} 50 ${end}`;
}

function MapTerritory({
  territory, nodes, progress, open, recommend, personal,
}: {
  territory: (typeof territories)[number];
  nodes: PracticeNode[];
  progress: LivePractice["progress"];
  open: (id: string) => void;
  recommend?: string;
  personal: () => void;
}) {
  const near = nodes.findIndex(({ id }) => id === recommend);
  const items = nodes.map((node) => ({ id: node.id, node: node as PracticeNode | null }));
  if (near >= 0) items.splice(near + 1, 0, { id: "personal", node: null });
  return (
    <section className={`pp-territory pp-${territory.id}`} id={`practice-${territory.id}`} aria-labelledby={`pp-title-${territory.id}`}>
      <header className="pp-territory-head">
        <div><p>№{territory.range}</p><h2 id={`pp-title-${territory.id}`}>{territory.title}</h2></div>
        <TerritoryArt kind={territory.graphic} />
      </header>
      <div className="pp-path">
        <div className="pp-field-art" aria-hidden="true">
          <ProductIcon name={islandAccents[territory.id]} size={56} />
        </div>
        <svg className="pp-track" viewBox={`0 0 100 ${items.length * nodeGap}`} preserveAspectRatio="none" aria-hidden="true">
          <path className="pp-track-base" d={pathFor(items.length)} vectorEffect="non-scaling-stroke" />
          <path className="pp-track-markers" d={pathFor(items.length)} vectorEffect="non-scaling-stroke" />
        </svg>
        <ol>
          {items.map(({ id, node }, index) => {
            const x = routePositions[index % routePositions.length];
            const style = { "--point": x + "%" } as CSSProperties;
            if (!node) return <li id="practice-personal" key={id} style={style} className={x >= 50 ? "pp-left" : ""}>
              <button type="button" className="pp-node pp-personal-node" onClick={personal}>
                <span className="pp-pin"><ProductIcon name="personal" /></span>
                <span className="pp-node-copy"><strong>Персональная</strong><small>Из разных тем</small></span>
              </button>
              <img src="./bop/coach.webp" className="pp-map-bop" alt="" loading="lazy" />
            </li>;
            const stats = summarizeNode(node, progress);
            const StoryIcon = graphics[storyIcons[node.id as keyof typeof storyIcons] ?? "compass"];
            return <li key={id} id={`practice-node-${id}`} style={style} className={x >= 50 ? "pp-left" : ""}>
              <button type="button" className={`pp-node pp-${stats.status}`} onClick={() => open(id)}>
                <span className="pp-pin">{node.number ?? <StoryIcon strokeWidth={1.8} />}</span>
                <span className="pp-node-copy">
                  <strong>{node.title}</strong>
                  <small>{stats.label}</small>
                </span>
              </button>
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
  const evidence = progress.families[family.id];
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
    personalAvailable: boolean;
  };
}) {
  return <div className="pp-training">
    <article className="pp-training-primary">
      <ProductIcon name="personal" />
      <div>
        <h2>Персональная тренировка</h2>
        <p>Подборка по твоим результатам из разных тем.</p>
        <button type="button" className="pp-main-action" onClick={choices.personal} disabled={!choices.personalAvailable}>
          Начать <ArrowRight size={19} />
        </button>
        {!choices.personalAvailable && <small>Подбор отключён в настройках</small>}
      </div>
      <img src="./bop/tablet.webp" alt="" loading="lazy" />
    </article>
    <div className="pp-mode-grid">
      {([
        ["errors", "Работа над ошибками", "Задания, где было трудно", choices.mistakes],
        ["mixed", "Смешанная", "Разные номера ОГЭ", choices.mixed],
        ["custom", "Своя подборка", "Выбери темы", choices.custom],
        ["exam", "Пробники", "Вариант или часть экзамена", choices.exam],
      ] as const).map(([icon, title, caption, choose]) => (
        <button key={icon} type="button" onClick={choose}>
          <div><ProductIcon name={icon} /><ArrowRight size={18} /></div>
          <strong>{title}</strong><small>{caption}</small>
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
  const [customNode, setCustomNode] = useState(rememberedCustomNode);
  const [modeMessage, setModeMessage] = useState("");
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const { view, selected } = context;
  const nodes = useMemo(() => practiceNodes(live), [live]);
  const progress = useMemo(() => live?.progress ?? projectPreview(state), [live, state]);
  const personalAvailable = live?.personalAvailable !== false;
  const suggested = live ? live.recommendedNode : String(bank.get(recommended(state, 1)[0])?.no ?? "");
  const recommendedNode = personalAvailable
    ? nodes.find((node) => node.id === suggested)?.id ?? nodes.find((node) => node.families.some(({ available }) => available))?.id
    : undefined;
  const node = nodes.find(({ id }) => id === selected);
  const detail = custom ? nodes.find(({ id }) => id === customNode) : node;
  const key = custom ? "custom" : node?.id ?? "";
  const draft = drafts[key] ?? { count: 5, selected: null };
  const relevant = custom ? nodes.filter((entry) => (entry.number ?? 1) < 20) : node ? [node] : [];
  const allFamilies = relevant.flatMap((entry) => entry.families).filter((family) => launchable(family, !!live));
  const checked = draft.selected ?? (custom ? [] : allFamilies.map(({ id }) => id));
  const checkedSet = new Set(checked);
  const activeFamilies = allFamilies.filter(({ id }) => checkedSet.has(id));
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

  useEffect(() => {
    const controller = new AbortController();
    const frame = requestAnimationFrame(() => {
      window.scrollTo(0, rememberedScroll[view]);
      if (selected) document.getElementById(`practice-node-${selected}`)?.scrollIntoView({ block: "nearest" });
      window.addEventListener("scroll", () => { rememberedScroll[view] = window.scrollY; }, { passive: true, signal: controller.signal });
    });
    return () => { controller.abort(); cancelAnimationFrame(frame); };
  }, [view, selected]);

  function changeContext(next: { view: View; selected: string | null }) {
    rememberedScroll[view] = window.scrollY;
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
    setJumpOpen(false);
    setSearch("");
    requestAnimationFrame(() => {
      const element = document.getElementById(`practice-${id}`);
      const motion = state.prefs.motion && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      element?.scrollIntoView({ block: "start", behavior: motion ? "smooth" : "instant" });
      element?.querySelector("button")?.focus({ preventScroll: true });
    });
  }

  const personal = () => run(() => launchPersonalPractice(state, go, launch, personalCount, live));
  const practice = () => {
    const title = custom ? "Своя подборка" : node?.title ?? "Практика";
    if (live) {
      const mode = custom ? "custom" : !node?.number && fullScene ? "scenario" : (node?.number ?? 0) >= 20 ? "written" : !node?.number ? "custom" : "number";
      const request: PracticeRequest = { mode, count: availableCount };
      if (mode === "scenario") request.scenario_id = node?.id;
      else {
        request.number = node?.number;
        if (node && !node.number) request.scenario_id = node.id;
        request.family_ids = activeFamilies.map(({ id }) => id);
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

  return <div className="pp-practice">
    <div className="pp-sticky">
      <header className="pp-head">
      <h1>Практика</h1>
      <div className="pp-view" role="group" aria-label="Раздел практики">
        <button type="button" aria-pressed={view === "route"} onClick={() => changeContext({ view: "route", selected: null })}>Маршрут</button>
        <button type="button" aria-pressed={view === "training"} onClick={() => changeContext({ view: "training", selected: null })}>Тренировки</button>
      </div>
      </header>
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
      {search.trim() ? <section className="pp-search-results" aria-label="Результаты поиска">
        {results.length ? results.map((entry) => <button type="button" key={entry.id} onClick={() => changeContext({ view, selected: entry.id })}>
          <span>{entry.number ? "№" + entry.number : "№1–5"}</span><strong>{entry.title}</strong><ChevronRight size={18}/>
        </button>) : <p role="status">Таких тем нет. Попробуй другой запрос.</p>}
      </section> : <>
        <div className="pp-map">
          {territories.map((territory) => <MapTerritory key={territory.id} territory={territory} nodes={nodeChildren(nodes, territory)} progress={progress} open={(id) => changeContext({ view, selected: id })} recommend={recommendedNode} personal={personal} />)}
        </div>
        <p className="pp-map-end"><CircleCheck size={19}/> Все номера ОГЭ</p>
      </>}
    </> : <TrainingMenu choices={{
      personal, personalAvailable,
      mixed: () => live ? run(() => live.launch({ mode: "mixed", count: 5 })) : launch("mixed", previewMixed(state, 5), "Смешанная тренировка"),
      mistakes: () => {
        if (live) run(() => live.launch({ mode: "mistakes", count: 5 }));
        else {
          const ids = previewMistakes(state, 5);
          if (ids.length) launch("mistakes", ids, "Работа над ошибками");
          else setModeMessage("В журнале пока нет заданий для повторения.");
        }
      },
      custom: () => {
        setCustom(true);
        setCustomNode(customNode || nodes.find((entry) => (entry.number ?? 1) < 20 && entry.families.some((family) => launchable(family, !!live)))?.id || "");
      },
      exam: () => go("exam"),
    }} />}
    {modeMessage && !node && !custom && <p className="pp-message" role="status">{modeMessage}</p>}
    <Sheet title={title} open={!!node || custom} onOpenChange={(open) => {
      if (open) return;
      if (custom) setCustom(false);
      if (node) changeContext({ view, selected: null });
      setModeMessage("");
    }}>
      <div className="pp-details">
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
        {detail && <fieldset className="pp-families">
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
        {allFamilies.length > 0 ? <div className="pp-detail-footer">
          {custom && activeFamilies.length >= 50 && <small>Выбрано 50 типов</small>}
          <label>Заданий
            <select value={draft.count} onChange={(event) => changeDraft({ ...draft, count: Number(event.currentTarget.value) })}>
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
