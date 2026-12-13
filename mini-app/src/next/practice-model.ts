import { questions, type Question } from "../questions";
import { bank, recommended, type AppState } from "../store";
import type { Launch, NextScreen } from "./model";
import { examGroupForTypes, examGroupLabel, type ExamFocus, type ExamProgress } from "./exam-progress";
import { scoreMatch } from "./vendor/action-search";
import catalog from "./practice-catalog.json";

export interface PracticeFamily {
  id: string;
  title: string;
  available: boolean;
  number?: number;
  group?: string;
  ids?: string[];
  published?: boolean;
  familyIds?: string[];
  type_id?: string;
  type_title?: string;
  mathType?: boolean;
}

export type PracticeLevel = "basic" | "intermediate" | "advanced";

interface CatalogNode {
  title: string;
  topics?: {
    id: string;
    title: string;
    skills: { id: string; title: string; family_ids: string[] }[];
    types?: { id: string; title: string; family_ids: string[] }[];
  }[];
  levels?: Record<PracticeLevel, string[]>;
  families: PracticeFamily[];
  available?: boolean;
}

export interface PracticeCatalog {
  stories: (CatalogNode & { id: string })[];
  numbers: (CatalogNode & { number: number })[];
}

export interface PracticeEvidence {
  stage: string;
  practice: number;
  target: number;
  attempts: number;
}

export interface WrittenPracticeEvidence {
  issued?: number;
  first_full?: number;
  first_graded?: number;
  subtypes?: { subtype_id?: string; id?: string; title?: string; first_full: number; first_graded: number }[];
}

export interface PracticeRequest {
  mode: "personal" | "mistakes" | "mixed" | "custom" | "scenario" | "number" | "written" | "exam";
  number?: number;
  family_ids?: string[];
  skill_ids?: string[];
  type_ids?: string[];
  level?: PracticeLevel;
  scenario_id?: string;
  count?: number;
}

export interface LivePractice {
  catalog: PracticeCatalog;
  progress: {
    families: Record<string, PracticeEvidence>;
    skills?: Record<string, PracticeEvidence>;
    types?: Record<string, { answered_tasks: number; correct: number }>;
    written?: Record<string, WrittenPracticeEvidence>;
    exam?: ExamProgress;
  };
  recommendedNode?: string;
  personalAvailable?: boolean;
  personalReason?: string;
  activeMode?: string;
  mistakeCount?: number;
  motion?: boolean;
  launch: (request: PracticeRequest) => void | Promise<void>;
}

export interface PracticeNode extends CatalogNode {
  id: string;
  number?: number;
}

export const territories = [
  { id: "practical", title: "Практическая математика", range: "1–5", from: 1, to: 5 },
  { id: "algebra", title: "Алгебра и вероятность", range: "6–14", from: 6, to: 14 },
  { id: "geometry", title: "Геометрия", range: "15–19", from: 15, to: 19 },
  { id: "written", title: "Вторая часть", range: "20–25", from: 20, to: 25 },
] as const;

export const storyIcons = {
  TYRES: "tyre", FLAT: "floor", TARIFF: "signal", PAPER: "paper",
  GARDEN: "garden", STOVE: "stove", ROUTE: "compass",
} as const;

export const practiceTarget = 3;

const localByFamily = new Map<string, Question[]>();
for (const question of questions) {
  if (!question.family) continue;
  const pool = localByFamily.get(question.family) ?? [];
  pool.push(question);
  localByFamily.set(question.family, pool);
}

export function previewCards(family: PracticeFamily): string[] {
  return family.ids ?? (localByFamily.get(family.id) ?? []).map(({ id }) => id);
}

function mergeFamilies(staticFamilies: PracticeFamily[], live?: CatalogNode) {
  if (!live) return staticFamilies;
  const remote = new Map(live.families.map((family) => [family.id, family]));
  return [
    ...staticFamilies.map((family) => {
      const match = remote.get(family.id);
      remote.delete(family.id);
      return {
        ...family,
        ...match,
        title: family.title,
        published: family.available,
        available: live.available !== false && !!match?.available,
      };
    }),
    ...[...remote.values()].map((family) => ({
      ...family,
      available: live.available !== false && family.available,
    })),
  ];
}

function practicalTypes(families: PracticeFamily[]) {
  const groups = new Map<string, PracticeFamily>();
  for (const family of families) {
    const id = family.type_id ?? family.id;
    const existing = groups.get(id);
    if (!existing && !family.type_id && !family.type_title) {
      groups.set(id, family);
      continue;
    }
    const available = !!existing?.available || family.available;
    const familyIds = [
      ...(existing?.familyIds ?? (existing?.available ? [existing.id] : [])),
      ...(family.available ? [family.id] : []),
    ];
    groups.set(id, {
      ...(existing ?? family), id, type_id: id, available, familyIds,
      title: family.type_title ?? existing?.type_title ?? existing?.title ?? family.title,
    });
  }
  return [...groups.values()].sort((left, right) => (left.number ?? 0) - (right.number ?? 0));
}

const source: PracticeCatalog = catalog;
export function practiceNodes(live?: LivePractice, showTypes = false): PracticeNode[] {
  const withStatus = (node: PracticeNode, remote?: CatalogNode) => {
    const entries = remote?.topics
      ? remote.topics.flatMap((topic) => {
        const types = showTypes ? topic.types : undefined;
        return (types ?? topic.skills).map((item): PracticeFamily => ({
          id: item.id, title: item.title, group: topic.title,
          available: remote.available !== false, familyIds: item.family_ids, mathType: Boolean(types),
        }));
      })
      : mergeFamilies(node.families, remote);
    const families = live?.progress.exam && (node.number ?? 1) <= 5 && !remote?.topics
      ? practicalTypes(entries)
      : entries;
    return {
      ...node,
      topics: remote?.topics,
      levels: remote?.levels,
      families: live && !remote
        ? families.map((family) => ({ ...family, published: family.available, available: false }))
        : families,
    };
  };
  return [
    ...source.stories.map((story) => withStatus(story, live?.catalog.stories.find(({ id }) => story.id === id))),
    ...source.numbers.map((entry) => withStatus(
      { ...entry, id: String(entry.number) },
      live?.catalog.numbers.find(({ number }) => entry.number === number),
    )),
  ];
}

export function nodeChildren(nodes: PracticeNode[], territory: (typeof territories)[number]) {
  return nodes.filter((node) => !node.number
    ? territory.from === 1
    : node.number >= territory.from && node.number <= territory.to);
}

export function practiceNodeForFamily(catalog: PracticeCatalog, familyId: string) {
  const matches = (node: CatalogNode) => node.available !== false &&
    (node.families.some((family) => family.id === familyId && family.available) ||
      node.topics?.some(({ skills, types }) => [...skills, ...types ?? []].some(
        (skill) => skill.id === familyId || skill.family_ids.includes(familyId),
      )));
  return catalog.stories.find(matches)?.id ?? catalog.numbers.find(matches)?.number.toString();
}

export function examFocusRequest(focus: Pick<ExamFocus, "number" | "focus">, node?: PracticeNode): PracticeRequest {
  return {
    mode: "custom", number: focus.number, family_ids: focus.focus,
    ...(node && !node.number && { scenario_id: node.id }), count: 1,
  };
}

export function progressHash(node?: string | number, view?: "journal" | "exams" | "written") {
  const params = new URLSearchParams();
  if (node) params.set("node", String(node));
  if (view) params.set("view", view);
  return "#progress" + (params.size ? "?" + params.toString() : "");
}

export function resultHash(id: string) {
  return "#result?session=" + encodeURIComponent(id);
}

export function practiceHash(node?: string, view?: "training") {
  return "#practice" + (node ? "?node=" + encodeURIComponent(node) : view ? "?view=training" : "");
}

export function practiceContext(hash: string) {
  const params = new URLSearchParams(hash.split("?")[1] ?? "");
  return { node: params.get("node"), training: params.get("view") === "training" };
}

function normalized(input: string) {
  return input.toLocaleLowerCase("ru").replace(/ё/g, "е").replace(/№/g, "").trim();
}

export function findNodes(nodes: PracticeNode[], query: string) {
  const search = normalized(query);
  if (!search) return [];
  if (/^[1-5]$/.test(search) || search === "1-5" || search === "1–5") {
    return nodes.filter((node) => !node.number);
  }
  if (/^\d+$/.test(search)) return nodes.filter((node) => String(node.number) === search);
  const exact=nodes.filter((node) => normalized(node.title).includes(search)
    || node.families.some((family) => normalized(family.title).includes(search)
      || (family.group && normalized(family.group).includes(search))));
  if(exact.length || search.length<3)return exact;
  return nodes.map(node=>({node,score:scoreMatch(node.title,search)}))
    .filter((entry):entry is {node:PracticeNode;score:number}=>entry.score!==null)
    .sort((a,b)=>b.score-a.score).slice(0,6).map(entry=>entry.node);
}

export function projectPreview(state: AppState) {
  const families: Record<string, PracticeEvidence> = {};
  const written: Record<string, WrittenPracticeEvidence> = {};
  const seen = new Set<string>();
  const writtenByCard = new Map(source.numbers.flatMap((node) => node.families
    .flatMap((family) => (family.ids ?? []).map((id) => [id, family.id] as const))));
  for (const run of [...state.history].reverse()) {
    for (const item of run.items) {
      const question = bank.get(item.id);
      if (!question?.family) continue;
      if (question.no >= 20) {
        const entry = written[question.no] ??= { issued: 0, first_full: 0, first_graded: 0, subtypes: [] };
        entry.issued = (entry.issued ?? 0) + 1;
        const subtypeId = writtenByCard.get(item.id);
        const first = !seen.has(item.id);
        seen.add(item.id);
        if (!first || item.selfScore === undefined || !subtypeId) continue;
        const subtypes = entry.subtypes ??= [];
        let subtype = subtypes.find(({ subtype_id }) => subtype_id === subtypeId);
        if (!subtype) {
          subtype = { subtype_id: subtypeId, first_graded: 0, first_full: 0 };
          subtypes.push(subtype);
        }
        subtype.first_graded += 1;
        subtype.first_full += Number(item.selfScore === question.maxScore);
        entry.first_graded = (entry.first_graded ?? 0) + 1;
        entry.first_full = (entry.first_full ?? 0) + Number(item.selfScore === question.maxScore);
        continue;
      }
      if (!item.attempts) continue;
      const evidence = families[question.family] ??= {
        stage: "unchecked", practice: 0, target: practiceTarget, attempts: 0,
      };
      evidence.attempts += item.attempts;
      if (seen.has(item.id)) continue;
      seen.add(item.id);
      const independent = item.correct && !item.hinted && item.attempts === 1;
      evidence.practice = independent ? Math.min(evidence.practice + 1, evidence.target) : 0;
      evidence.stage = evidence.practice === evidence.target ? "confirmed" : evidence.practice > 0 ? "practice" : "check";
    }
  }
  return { families, written };
}

export function evidenceFor(progress: LivePractice["progress"], id: string) {
  return progress.skills?.[id] ?? progress.families[id];
}

export function typeResultLabel(progress: LivePractice["progress"], typeId: string): string {
  const stats = progress.types?.[typeId];
  return stats?.answered_tasks
    ? `Решено верно ${stats.correct} из ${stats.answered_tasks}`
    : "Ещё нет ответов";
}

export function masterySummary(progress: LivePractice["progress"], ids: string[]) {
  const unique = [...new Set(ids)];
  const confirmed = unique.filter((id) => evidenceFor(progress, id)?.stage === "confirmed").length;
  const started = unique.some((id) => {
    const row = evidenceFor(progress, id);
    return !!row && (row.attempts > 0 || row.stage !== "unchecked");
  });
  return { confirmed, total: unique.length, started };
}

export function masteryIds(node: PracticeNode, topicId?: string): string[] {
  return node.topics
    ? node.topics.filter(({ id }) => !topicId || id === topicId)
      .flatMap(({ skills }) => skills.map(({ id }) => id))
    : node.families.filter(({ available }) => available).map(({ id }) => id);
}

export function examProgressForNode(node: PracticeNode, exam?: ExamProgress) {
  if (!exam) return undefined;
  return node.number ? exam.numbers[node.id] : examGroupForTypes(exam, node.families.map(({ id }) => id));
}

export function summarizeNode(
  node: PracticeNode,
  progress: LivePractice["progress"],
) {
  const eligible = node.families.filter(({ available }) => available);
  if (!eligible.length) return { status: "unavailable", label: "Недоступно" };
  if ((node.number ?? 0) >= 20) {
    const written = progress.written?.[node.id];
    const total = written?.first_graded ?? 0;
    return {
      status: (written?.issued || total) ? "in-progress" : "unstarted",
      label: total ? `${written?.first_full ?? 0}/${total} на 2 балла` : "Письменное решение",
    };
  }
  if (progress.exam) {
    const exam = examProgressForNode(node, progress.exam);
    if (!exam) return { status: "unstarted", label: "Нет данных" };
    const status = { confirmed: "mastered", unchecked: "unstarted", practice: "in-progress", check: "attention", gap: "attention" }[exam.stage];
    return { status, label: examGroupLabel(exam), completed: exam.confirmed, total: exam.total };
  }
  const { confirmed: completed, total, started } = masterySummary(progress, masteryIds(node));
  return {
    status: total && completed === total ? "mastered" : started ? "in-progress" : "unstarted",
    label: `Закреплено ${completed} из ${total} навыков`,
    completed,
    total,
  };
}

export function launchPersonalPractice(
  state: AppState,
  go: (screen: NextScreen) => void,
  launch: Launch,
  count = 3,
  live?: LivePractice,
) {
  if (live) return live.activeMode === "personal" ? go("solve") : live.launch({ mode: "personal", count });
  if (state.active?.mode === "practice" && state.active.title === "Тренировка с Бопом") return go("solve");
  launch("practice", recommended(state, count), "Тренировка с Бопом");
}

export function previewMixed(state: AppState, count: number) {
  const seen = new Set<number>();
  const recent = new Set(state.history.flatMap(({ items }) => items.map(({ id }) => id)));
  return [...questions]
    .filter(({ no }) => no >= 6 && no <= 19)
    .map((question) => ({ question, random: Math.random() }))
    .sort((a, b) => Number(recent.has(a.question.id)) - Number(recent.has(b.question.id)) || a.random - b.random)
    .map(({ question }) => question)
    .filter(({ no }) => {
      if (seen.has(no)) return false;
      seen.add(no);
      return true;
    })
    .slice(0, count)
    .map(({ id }) => id);
}

export function previewMistakes(state: AppState, count: number) {
  const seen = new Set<string>();
  return state.history.flatMap(({ items }) => items).filter((item) => {
    if (!item.attempts || seen.has(item.id)) return false;
    seen.add(item.id);
    return item.no < 20 && (!item.correct || item.hinted || item.attempts > 1);
  }).slice(0, count).map(({ id }) => id);
}
