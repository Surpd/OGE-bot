import { useEffect, useMemo, useState, type ReactNode } from "react";
import { MetricRail } from "./ArenaPresentation";
import type { Bootstrap } from "./api";
import { ArrowRight, ProductIcon } from "./icons";
import {
  evidenceFor, practiceContext, practiceHash, practiceNodes, summarizeNode,
  type PracticeNode,
} from "./practice-model";
import {
  activityDays, formatHistoryOutcome, type ExamResult,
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

function Summary({ total, confirmed, target }: {
  total?: ProgressMetrics; confirmed: number; target: number;
}) {
  const rate = total?.success_rate;
  return <section className="sport-mastery">
    <img src="./club/icons/progress.webp" width="116" height="116" alt="" />
    <h2>Закрепление типов</h2>
    {target > 0 ? <>
      <strong>{confirmed}<small>/{target}</small></strong>
      <MetricRail progress={confirmed} target={target} label="Закрепление типов" />
    </> : <p>Данные по типам пока недоступны.</p>}
    {total && <dl className="sport-study-stats">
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

function Mastery({ territories, progress, nodes, selected, clear }: {
  territories: Bootstrap["arena"]["territories"]; progress: LiveProgressData; nodes: PracticeNode[]; selected?: PracticeNode; clear: () => void;
}) {
  const priority = { reopened: 3, gap: 3, check: 1 } as Record<string, number>;
  const needsWork = nodes.flatMap((node) => node.families
    .map((family) => ({ node, family, state: evidenceFor(progress, family.id) ?? { stage: "unchecked", attempts: 0 } }))
    .filter(({ family, state }) => family.available && state && priority[state.stage]))
    .sort((a, b) => priority[b.state.stage] - priority[a.state.stage] || b.state.attempts - a.state.attempts)
    .slice(0, 5);
  const topics = selected ? [selected] : nodes;

  return <>
    <section className="lp-card lp-territories" aria-labelledby="lp-mastery-title">
      <header className="lp-section-head"><div><h2 id="lp-mastery-title">Что уже получается</h2></div></header>
      {!territories.length && <p>Разделы появятся вместе с данными о закреплении.</p>}
      {territories.map((area) => <div key={area.id}>
        <span>{groupTitles[area.id] ?? area.id}</span><strong>{area.confirmed}/{area.target}</strong>
        <progress value={area.confirmed} max={Math.max(1, area.target)} aria-label={groupTitles[area.id] ?? area.id} />
      </div>)}
    </section>
    {!selected && needsWork.length > 0 && <section className="lp-card" aria-labelledby="lp-focus-title">
      <h2 id="lp-focus-title">Стоит повторить</h2>
      <ul className="lp-focus">
        {needsWork.map(({ node, family }) => <li key={family.id}>
          <a href={practiceHash(node.id)}><span>{node.number ? `№${node.number}` : node.title} · {family.title}</span><ArrowRight size={17} /></a>
        </li>)}
      </ul>
    </section>}
    <section className="lp-card" aria-labelledby="lp-types-title">
      <header className="lp-section-head">
        <h2 id="lp-types-title">{selected ? selected.title : "Номера и навыки"}</h2>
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
              const confirmed = members.filter(({ id }) => evidenceFor(progress, id)?.stage === "confirmed").length;
              return <details key={topic.id}>
                <summary><span><strong>{topic.title}</strong><small>Закреплено {confirmed} из {members.length}</small></span></summary>
                <ul>{members.map((family) => {
                  const state = evidenceFor(progress, family.id);
                  return <li key={family.id}><span>{family.title}</span>
                    <small>{stageLabels[state?.stage ?? "unchecked"]}{!!state?.practice && ` · ${state.practice} из ${state.target} подряд`}</small>
                  </li>;
                })}</ul>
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

function Journal({ progress, replay, selected }: {
  progress: LiveProgressData; replay: (id: string) => void; selected?: PracticeNode;
}) {
  const [mode, setMode] = useState<"history" | "errors">("history");
  const source = progress[mode];
  const list = selected ? source.filter((entry) => selected.number
    ? entry.number === selected.number
    : entry.story_code === selected.id || entry.family_id?.startsWith(selected.id + "-")) : source;
  const total = mode === "errors" ? progress.errors_total : progress.history_total;

  return <section className="lp-card" aria-labelledby="lp-journal-title">
    <h2 id="lp-journal-title">Журнал заданий</h2>
    <div className="lp-segment" role="group" aria-label="Фильтр журнала">
      <button type="button" aria-pressed={mode === "history"} onClick={() => setMode("history")}>Решения</button>
      <button type="button" aria-pressed={mode === "errors"} onClick={() => setMode("errors")}>Ошибки</button>
    </div>
    {list.length ? <>
      {typeof total === "number" && total > source.length && <p className="lp-muted">Последние {source.length} из {total}</p>}
      <ol className="lp-journal">
        {list.map((entry) => <li key={entry.record_id}>
          <div><time dateTime={entry.issued_at}>{dateLabel(entry.issued_at)}</time>
            <strong>№{entry.number}{entry.family_name ? ` · ${entry.family_name}` : ""}</strong>
            <small>{formatHistoryOutcome(entry)}</small></div>
          {mode === "errors" && <button type="button" className="lp-link" onClick={() => replay(entry.record_id)}>
            Повторить <ArrowRight size={16} />
          </button>}
        </li>)}
      </ol>
    </> : <p className="lp-muted">{
      selected ? "Среди последних записей по этой теме ничего нет." :
        mode === "history" ? "Здесь появятся задания и результаты." : "В журнале пока нет заданий для повторения."
    }</p>}
  </section>;
}

export function Exams({ results }: { results?: ExamResult[] }) {
  return <section className="lp-card" aria-labelledby="lp-exam-title">
    <header className="lp-section-head"><div><h2 id="lp-exam-title">Пробники</h2><p>Первичные баллы за завершённые варианты</p></div>
      <a className="lp-link" href="#exam">К пробникам <ArrowRight size={16} /></a>
    </header>
    {results?.length ? <ol className="lp-exams">
      {[...results].sort((a, b) => b.day.localeCompare(a.day)).map((exam) => <li key={exam.id}>
        <span><time dateTime={exam.day}>{dateLabel(exam.day)}</time><strong>{exam.score}/{exam.max_points} баллов</strong></span>
        <progress value={exam.score} max={exam.max_points} aria-label={`${dateLabel(exam.day)}: ${exam.score} из ${exam.max_points} баллов`} />
      </li>)}
    </ol> : <p className="lp-muted">{results ? "Завершённых пробников пока нет." : "История пробников пока недоступна."}</p>}
  </section>;
}

function requestedView(): "mastery" | "journal" | "exams" {
  const view = new URLSearchParams(location.hash.split("?")[1]).get("view");
  return view === "journal" || view === "exams" ? view : "mastery";
}

export function ProgressDashboard({ nodes, progress, territories, day, streak, journal }: {
  nodes: PracticeNode[]; progress: LiveProgressData; territories: Bootstrap["arena"]["territories"];
  day: string; streak: number; journal: (selected?: PracticeNode) => ReactNode;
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
  const confirmed = territories.reduce((sum, area) => sum + area.confirmed, 0);
  const target = territories.reduce((sum, area) => sum + area.target, 0);

  return <div className="lp-progress sport-progress">
    <header className="lp-heading"><h1>Учебный прогресс</h1></header>
    <Summary total={progress.total} confirmed={confirmed} target={target} />
    <div className="lp-segment lp-segment-main" role="group" aria-label="Раздел учебного прогресса">
      {([["mastery", "Освоение"], ["journal", "История"], ["exams", "Пробники"]] as const).map(([id, label]) => (
        <button type="button" key={id} aria-pressed={view === id} onClick={() => {
          const params = new URLSearchParams(location.hash.split("?")[1]);
          if (id === "mastery") params.delete("view"); else params.set("view", id);
          location.hash = "progress" + (params.size ? "?" + params.toString() : "");
        }}>{label}</button>
      ))}
    </div>
    {view === "mastery" && <Mastery territories={territories} progress={progress} nodes={nodes} selected={selected} clear={() => {
      location.hash = "progress";
    }} />}
    {view === "journal" && <>
      {journal(selected)}
      {!selected && progress.activity?.some((row) => row.answered > 0) &&
        <Activity rows={progress.activity} end={day} streak={streak} />}
    </>}
    {view === "exams" && <Exams results={progress.exams} />}
  </div>;
}

export default function LiveProgress({ data, replay }: {data: Bootstrap; replay: (id: string) => void}) {
  const nodes = useMemo(() => practiceNodes({ catalog: data.catalog, progress: data.progress, launch: () => {} }), [data.catalog, data.progress]);
  return <ProgressDashboard nodes={nodes} progress={data.progress} territories={data.arena.territories}
    day={data.arena.day} streak={data.arena.streak}
    journal={(selected) => <Journal progress={data.progress} replay={replay} selected={selected} />} />;
}
