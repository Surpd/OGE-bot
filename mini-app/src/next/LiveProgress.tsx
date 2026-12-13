import { useEffect, useMemo, useState, type ReactNode } from "react";
import { MetricRail } from "./ArenaPresentation";
import type { Bootstrap } from "./api";
import LiveJournal from "./LiveJournal";
import { ArrowRight, ChevronDown, ProductIcon } from "./icons";
import {
  examDiagnostic, examExpansionNote, examGroupLabel, examMissingNote, examRules, examTotals, examTypeEvidence, examTypeGoal, examTypeLabel, examTypeNext,
  type ExamProgress,
} from "./exam-progress";
import {
  evidenceFor, examFocusRequest, examProgressForNode, masterySummary, practiceContext, practiceHash, practiceNodes, progressHash, resultHash, summarizeNode,
  typeResultLabel,
  type PracticeFamily, type PracticeNode, type PracticeRequest,
} from "./practice-model";
import {
  activityDays, type ExamResult,
  type LiveProgressData, type ProgressDay, type ProgressMetrics,
} from "./live-progress-model";
import "./live-progress.css";

const formatDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "short", timeZone: "Europe/Moscow",
});
const fullDate = new Intl.DateTimeFormat("ru-RU", {
  weekday: "long", day: "numeric", month: "long", timeZone: "Europe/Moscow",
});
const report = new Intl.NumberFormat("ru-RU");

const stageLabels: Record<string, string> = {
  unchecked: "Нет данных", check: "Нужно проверить", gap: "Нужно потренировать",
  practice: "Закрепляется", confirmed: "Закреплено", reopened: "Нужно потренировать",
};
const groupTitles: Record<string, string> = {
  scenarios: "Практические задачи", algebra: "Алгебра и вероятность", geometry: "Геометрия",
};

function dateLabel(value: string | undefined, full = false) {
  if (!value) return "";
  const time = Date.parse(value.length === 10 ? value + "T12:00:00Z" : value);
  return Number.isFinite(time) ? (full ? fullDate : formatDate).format(time) : "";
}

function Summary({ total, confirmed, target, exam }: {
  total?: ProgressMetrics; confirmed: number; target: number; exam?: ReturnType<typeof examTotals>;
}) {
  const rate = total?.success_rate;
  const title = exam ? "Закреплено номеров ОГЭ" : "Закрепление навыков";
  return <section className="sport-mastery">
    <img src="./club/icons/progress.webp" width="116" height="116" alt="" />
    <h2>{title}</h2>
    {target > 0 ? <>
      <strong>{confirmed}<small>/{target}</small></strong>
      <MetricRail progress={confirmed} target={target} label={title} />
    </> : <p>Данные по типам пока недоступны.</p>}
    {exam ? <dl className="sport-study-stats">
      <div><dt>Начато номеров</dt><dd>{exam.started}</dd></div>
      <div><dt>Закреплено типов</dt><dd>{exam.typesConfirmed}</dd></div>
    </dl> : total && <dl className="sport-study-stats">
      <div><dt>Решено верно</dt><dd>{report.format(total.correct)}</dd></div>
      {typeof rate === "number" && <div><dt>Доля верных</dt><dd>{report.format(Math.round(rate))}%</dd></div>}
    </dl>}
  </section>;
}

function Activity({ rows, end, streak }: { rows: ProgressDay[]; end: string; streak: number }) {
  const days = activityDays(rows, end);
  const recent = days.slice(-7);
  const max = Math.max(1, ...recent.map(({ answered }) => answered));
  const [picked, setPicked] = useState(end);
  const selected = days.find(({ day }) => day === picked) ?? days.at(-1);
  return <section className="lp-card" aria-labelledby="lp-activity-title">
    <header className="lp-section-head">
      <div><h2 id="lp-activity-title">Динамика решений</h2><p>Последние 7 дней</p></div>
      <span className="lp-streak"><ProductIcon name="streak" size={25} />{streak} дн.</span>
    </header>
    <div className="lp-chart-legend"><span>С ответом</span><span>Верно</span></div>
    <ol className="lp-chart" aria-label="Количество заданий по дням">
      {recent.map(({ day, answered, correct }) => <li key={day}>
        <button type="button" aria-pressed={selected?.day === day}
          aria-label={`${dateLabel(day)}: с ответом ${answered}, верно ${correct}`}
          onClick={() => setPicked(day)}>
          <div className="lp-chart-track" aria-hidden="true">
            <span style={{ height: Math.max(answered ? 7 : 0, answered * 100 / max) + "%" }} />
            <span style={{ height: Math.max(correct ? 7 : 0, correct * 100 / max) + "%" }} />
          </div>
          <time dateTime={day}>{day.slice(-2)}</time>
        </button>
      </li>)}
    </ol>
    <h3>Календарь занятий</h3>
    <ol className="lp-calendar" aria-label="Дни с ответами за две недели">
      {days.map(({ day, answered }) => <li key={day}>
        <button type="button" data-active={answered > 0} aria-pressed={selected?.day === day}
          aria-label={`${dateLabel(day, true)}, заданий с ответом: ${answered}`}
          onClick={() => setPicked(day)}>{day.slice(-2)}</button>
      </li>)}
    </ol>
    {selected && <p className="lp-day-detail" aria-live="polite">
      <strong>{dateLabel(selected.day, true)}</strong>
      <span>С ответом: {selected.answered} · верно: {selected.correct} · самостоятельно: {selected.independent}</span>
    </p>}
  </section>;
}

function Mastery({ territories, progress, nodes, selected, clear, writtenOnly }: {
  territories: Bootstrap["arena"]["territories"];
  writtenOnly?: boolean; progress: LiveProgressData; nodes: PracticeNode[]; selected?: PracticeNode; clear: () => void;
}) {
  const priority = { reopened: 3, gap: 3, check: 1 } as Record<string, number>;
  const needsWork = nodes.flatMap((node) => node.families
    .map((family) => ({ node, family, state: evidenceFor(progress, family.id) ?? { stage: "unchecked", attempts: 0 } }))
    .filter(({ family, state }) => family.available && state && priority[state.stage]))
    .sort((a, b) => priority[b.state.stage] - priority[a.state.stage] || b.state.attempts - a.state.attempts)
    .slice(0, 5);
  const topics = selected ? [selected] : nodes;

  return <>
    {!writtenOnly && <section className="lp-card lp-territories" aria-labelledby="lp-mastery-title">
      <header className="lp-section-head"><div><h2 id="lp-mastery-title">Что уже получается</h2></div></header>
      {!territories.length && <p>Разделы появятся вместе с данными о закреплении.</p>}
      {territories.map((area) => <div key={area.id}>
        <span>{groupTitles[area.id] ?? area.id}</span><strong>{area.confirmed}/{area.target}</strong>
        <progress value={area.confirmed} max={Math.max(1, area.target)} aria-label={groupTitles[area.id] ?? area.id} />
      </div>)}
    </section>}
    {!writtenOnly && !selected && needsWork.length > 0 && <section className="lp-card" aria-labelledby="lp-focus-title">
      <h2 id="lp-focus-title">Стоит повторить</h2>
      <ul className="lp-focus">
        {needsWork.map(({ node, family }) => <li key={family.id}>
          <a href={practiceHash(node.id)}><span>{node.number ? `№${node.number}` : node.title} · {family.title}</span><ArrowRight size={17} /></a>
        </li>)}
      </ul>
    </section>}
    <section className="lp-card" aria-labelledby="lp-types-title">
      <header className="lp-section-head">
        <h2 id="lp-types-title">{selected ? selected.title : writtenOnly ? "Письменная часть · №20–25" : "Номера и навыки"}</h2>
        {selected && <button className="lp-link" onClick={clear} type="button">Все номера</button>}
      </header>
      <div className="lp-types">
        {topics.map((node) => {
          const metrics = node.number ? progress.numbers?.[node.id] : undefined;
          const isWritten = (node.number ?? 0) >= 20;
          const subtypes = progress.written?.[node.id]?.subtypes;
          const families = node.families.filter(({ available, id, title }) => available
            || !!evidenceFor(progress, id)
            || (isWritten && subtypes?.some((row) => (row.subtype_id ?? row.id) === id || row.title === title)));
          return <details key={node.id} open={selected ? true : undefined}>
            <summary data-status={summarizeNode(node, progress).status}><span className="sport-topic-no">{node.number ?? "1–5"}</span><span><strong>{node.title}</strong>
              <small>{summarizeNode(node, progress).label}</small></span></summary>
            {metrics && metrics.answered_tasks > 0 && <p className="lp-detail-metric">
              Верно: {metrics.correct}/{metrics.answered_tasks} · с первой попытки: {metrics.first_correct}
            </p>}
            {node.topics ? node.topics.map((topic) => {
              const members = families.filter((family) => topic.skills.some(({ id }) => id === family.id));
              const { confirmed, total } = masterySummary(progress, topic.skills.map(({ id }) => id));
              return <details key={topic.id}>
                <summary><span><strong>{topic.title}</strong><small>Закреплено {confirmed} из {total} навыков</small></span></summary>
                <ul>{members.map((family) => {
                  const state = evidenceFor(progress, family.id);
                  return <li key={family.id}><span>{family.title}</span>
                    <small>{stageLabels[state?.stage ?? "unchecked"]}{!!state?.practice && ` · ${state.practice} из ${state.target} подряд`}</small>
                  </li>;
                })}</ul>
                {!!topic.types?.length && <ul aria-label="Результаты по типам задач">
                  {topic.types.map((item) => <li key={item.id}>
                    <span>{item.title}</span><small>{typeResultLabel(progress, item.id)}</small>
                  </li>)}
                </ul>}
              </details>;
            }) : families.length ? <ul>
              {families.map((family) => {
                const state = evidenceFor(progress, family.id);
                const grade = subtypes?.find((row) => (row.subtype_id ?? row.id) === family.id || row.title === family.title);
                const status = isWritten
                  ? grade?.first_graded ? `${grade.first_full}/${grade.first_graded} первых работ на 2 балла` : "Нет оценённых работ"
                  : stageLabels[state?.stage ?? "unchecked"] ?? "В работе";
                return <li key={family.id}>
                  <span>{family.title}</span>
                  <small>{status}{!isWritten && !!state?.practice && ` · ${state.practice}/${state.target} подряд`}</small>
                </li>;
              })}
            </ul> : <p className="lp-detail-metric">Здесь появятся результаты по типам.</p>}
            <a className="lp-link" href={practiceHash(node.id)}>Открыть в практике <ArrowRight size={16} /></a>
          </details>;
        })}
      </div>
    </section>
  </>;
}

function ExamTypeList({ families, exam, number, stories, launch, busy }: {
  families: PracticeFamily[]; exam: ExamProgress; number: number; stories: PracticeNode[];
  launch?: LiveLaunch; busy?: boolean;
}) {
  const rows = families.filter(({ id }) => exam.types[id] || examDiagnostic(id));
  if (!rows.length) return <p className="lp-detail-metric">Здесь появятся результаты по типам.</p>;
  return <ul className="lp-exam-types">
    {rows.map((family) => {
      const { id, title } = family;
      const state = exam.types[id];
      const started = state && state.stage !== "unchecked";
      const next = started && examTypeNext(state);
      const missing = started && examMissingNote(state);
      const story = stories.find((node) => node.families.some((item) => item.id === id));
      const focus = state?.focus?.length ? state.focus : family.familyIds ?? [id];
      const action = state?.stage === "confirmed" ? "Повторить тип" : "Тренировать тип";
      const train = family.available && state && launch && focus.length > 0;
      return <li key={id} data-unchecked={!!state && !started}>
        <strong>{title}</strong>
        <small>{examDiagnostic(id) ? "Смешанная проверка" : examTypeLabel(state)}</small>
        {started && state.stage !== "confirmed" && <p className="lp-type-evidence">
          <span>{examTypeEvidence(state)}</span>
          <progress value={state.practice} max={state.target} aria-label={`Самостоятельные решения: ${title}`} />
        </p>}
        {state?.expanded && <p>{examExpansionNote}</p>}
        {next && <p>{next}</p>}
        {missing && <p>{missing}</p>}
        {state && !started && <details className="lp-type-rule">
          <summary>Как закрепить</summary>
          <p>{examTypeGoal(state)}</p>
          {state.missing.length > 0 && <p>Проверь разные действия: {state.missing.join(", ")}.</p>}
        </details>}
        {train && <button className="lp-link" type="button" disabled={busy}
          aria-label={`${action} «${title}»`}
          onClick={() => launch(examFocusRequest({ number, focus }, story))}>
          {action} <ArrowRight size={16} aria-hidden="true" />
        </button>}
      </li>;
    })}
  </ul>;
}

type LiveLaunch = (request: PracticeRequest) => void;

function ExamMastery({ exam, nodes, progress, selected, clear, launch, busy }: {
  exam: ExamProgress; nodes: PracticeNode[]; progress: LiveProgressData; selected?: PracticeNode; clear: () => void;
  launch?: LiveLaunch; busy?: boolean;
}) {
  const stories = nodes.filter(({ number }) => !number);
  const title = selected ? `${selected.number ? `№${selected.number} · ` : ""}${selected.title}` : "Первая часть · №1–19";
  return <section className="lp-card" aria-labelledby="lp-types-title">
    <header className="lp-section-head">
      <h2 id="lp-types-title">{title}</h2>
      {selected && <button className="lp-link" onClick={clear} type="button">Все номера</button>}
    </header>
    <details className="lp-exam-rules">
      <summary>Как засчитываются задачи</summary>
      <p>{examRules}</p>
    </details>
    <div className="lp-types lp-exam-numbers">
      {(selected ? [selected] : nodes.filter(({ number }) => number && number <= 19)).map((node) => {
        const group = examProgressForNode(node, exam);
        const metrics = progress.numbers?.[node.id];
        const practicalNumber = node.number && node.number <= 5;
        const topics = node.topics;
        const firstTopic = topics?.find(({ id }) => exam.topics[id]?.stage !== "unchecked") ?? topics?.[0];
        const body = <>
          {metrics && metrics.answered_tasks > 0 && <p className="lp-detail-metric">
            Верных ответов: {metrics.correct} из {metrics.answered_tasks} · с первой попытки: {metrics.first_correct}
          </p>}
          {topics ? topics.map((topic) => {
            const category = exam.topics[topic.id];
            const repeatsNumber = selected && topics.length === 1 && category?.total === group?.total;
            const ids = new Set((topic.types ?? topic.skills).map(({ id }) => id));
            return <details key={topic.id} open={selected && topic.id === firstTopic?.id ? true : undefined}>
              <summary><span><strong>{topic.title}</strong>{category && !repeatsNumber && <small>{examGroupLabel(category)}</small>}</span>
                <ChevronDown size={16} aria-hidden="true" /></summary>
              <ExamTypeList families={node.families.filter(({ id }) => ids.has(id))} exam={exam}
                number={node.number ?? 1} stories={stories} launch={launch} busy={busy} />
            </details>;
          }) : node.number ? <ExamTypeList families={node.families} exam={exam} number={node.number}
            stories={stories} launch={launch} busy={busy} />
            : node.families.filter((family) => family.number).map((family) =>
              <ExamTypeList key={family.id} families={[family]} exam={exam} number={family.number ?? 1}
                stories={[node]} launch={launch} busy={busy} />)}
          <div className="lp-exam-actions">
            <a className="lp-link" href={practiceHash(practicalNumber ? undefined : node.id)}>
              {practicalNumber ? "Выбрать сюжет" : "Выбрать тренировку"} <ArrowRight size={16} aria-hidden="true" />
            </a>
            <a className="lp-link" href={progressHash(node.id, "journal")}>
              История заданий <ArrowRight size={16} aria-hidden="true" />
            </a>
          </div>
        </>;
        if (selected) return <div key={node.id} className="lp-exam-detail">
          {group && <p className="lp-detail-metric">{examGroupLabel(group)}</p>}
          {body}
        </div>;
        return <details key={node.id}>
          <summary data-status={summarizeNode(node, progress).status}>
            <span className="sport-topic-no">{node.number}</span>
            <span><strong>{node.title}</strong><small>{group ? examGroupLabel(group) : "Нет данных"}</small></span>
            <ChevronDown size={16} aria-hidden="true" />
          </summary>
          {body}
        </details>;
      })}
    </div>
  </section>;
}

export function Exams({ results, archived }: { results?: ExamResult[]; archived?: boolean }) {
  return <section className="lp-card" aria-labelledby="lp-exam-title">
    <header className="lp-section-head"><div><h2 id="lp-exam-title">Пробники</h2><p>Первичные баллы за завершённые варианты</p></div>
      <a className="lp-link" href="#exam">К пробникам <ArrowRight size={16} /></a>
    </header>
    {results?.length ? <ol className="lp-exams">
      {[...results].sort((a, b) => b.day.localeCompare(a.day)).map((exam) => <li key={exam.id}>
        <span><time dateTime={exam.day}>{dateLabel(exam.day)}</time><strong>{exam.score}/{exam.max_points} баллов</strong></span>
        <progress value={exam.score} max={exam.max_points} aria-label={`${dateLabel(exam.day)}: ${exam.score} из ${exam.max_points} баллов`} />
        {archived && <a className="lp-link" href={resultHash(exam.id)}>Итог пробника <ArrowRight size={16} aria-hidden="true" /></a>}
      </li>)}
    </ol> : <p className="lp-muted">{results ? "Завершённых пробников пока нет." : "История пробников пока недоступна."}</p>}
  </section>;
}

function requestedView(): "mastery" | "journal" | "exams" | "written" {
  const view = new URLSearchParams(location.hash.split("?")[1]).get("view");
  return view === "journal" || view === "exams" || view === "written" ? view : "mastery";
}

export function ProgressDashboard({ nodes, progress, territories, day, streak, journal, launch, busy }: {
  nodes: PracticeNode[]; progress: LiveProgressData; territories: Bootstrap["arena"]["territories"];
  day: string; streak: number; journal: (selected?: PracticeNode) => ReactNode; launch?: LiveLaunch; busy?: boolean;
}) {
  const [selectedId, setSelectedId] = useState(() => practiceContext(window.location.hash).node);
  const [view, setView] = useState(requestedView);
  const selected = nodes.find(({ id }) => id === selectedId);
  useEffect(() => {
    const update = () => {
      if (location.hash.startsWith("#progress")) {
        setSelectedId(practiceContext(window.location.hash).node);
        setView(requestedView());
      }
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const exam = progress.exam;
  const totals = exam && examTotals(exam);
  const confirmed = totals?.confirmed ?? territories.reduce((sum, area) => sum + area.confirmed, 0);
  const target = totals?.total ?? territories.reduce((sum, area) => sum + area.target, 0);
  const written = nodes.filter(({ number }) => (number ?? 0) >= 20);
  const showingWritten = view === "written" || (view === "mastery" && exam && (selected?.number ?? 0) >= 20);
  const clear = () => { location.hash = showingWritten ? progressHash(undefined, "written") : progressHash(); };
  const views: Array<[typeof view, string]> = [["mastery", exam ? "Номера" : "Освоение"],
    ["journal", "История"], ["exams", "Пробники"]];
  if (exam) views.splice(1, 0, ["written", "Письменная"]);

  return <div className="lp-progress sport-progress">
    <header className="lp-heading"><h1>Учебный прогресс</h1></header>
    {(!exam || view === "mastery" && !selected) && <Summary total={progress.total} confirmed={confirmed} target={target} exam={totals} />}
    <div className="lp-segment lp-segment-main" role="group" aria-label="Раздел учебного прогресса">
      {views.map(([id, label]) => (
        <button type="button" key={id} aria-pressed={showingWritten ? id === "written" : view === id} onClick={() => {
          const number = selected?.number ?? 0;
          const keepSelection = id !== "exams" && (id === "written" ? number >= 20 : number < 20);
          location.hash = progressHash(keepSelection ? selectedId ?? undefined : undefined, id === "mastery" ? undefined : id);
        }}>{label}</button>
      ))}
    </div>
    {showingWritten && <Mastery territories={territories} progress={progress} nodes={written}
      selected={(selected?.number ?? 0) >= 20 ? selected : undefined} writtenOnly clear={clear} />}
    {view === "mastery" && !showingWritten && (exam
      ? <ExamMastery exam={exam} progress={progress} nodes={nodes} selected={selected} clear={clear} launch={launch} busy={busy} />
      : <Mastery territories={territories} progress={progress} nodes={nodes} selected={selected} clear={clear} />)}
    {view === "journal" && <>
      {journal(selected)}
      {!selected && progress.activity?.some((row) => row.answered > 0) &&
        <Activity rows={progress.activity} end={day} streak={streak} />}
    </>}
    {view === "exams" && <Exams results={progress.exams} archived={!!launch} />}
  </div>;
}

export default function LiveProgress({ data, replay, launch, busy }: {
  data: Bootstrap; replay: (id: string) => void; launch: LiveLaunch; busy?: boolean;
}) {
  const nodes = useMemo(() => {
    const exam = data.progress.exam;
    const catalogNodes = practiceNodes({ catalog: data.catalog, progress: data.progress, launch: () => {} }, !!exam);
    if (!exam) return catalogNodes;
    const stories = catalogNodes.filter(({ number }) => !number);
    const practical = [1, 2, 3, 4, 5].map((number): PracticeNode => ({
      id: String(number), number, title: "Практические задачи",
      families: stories.flatMap((story) => story.families.filter((family) => family.number === number)),
    }));
    return [...practical, ...catalogNodes];
  }, [data.catalog, data.progress]);
  return <ProgressDashboard nodes={nodes} progress={data.progress} territories={data.arena.territories}
    day={data.arena.day} streak={data.arena.streak} launch={launch} busy={busy}
    journal={(selected) => <LiveJournal key={selected?.id} catalog={data.catalog} replay={replay} selected={selected}
      exam={data.progress.exam} launch={launch} busy={busy} />} />;
}
