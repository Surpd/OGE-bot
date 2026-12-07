import { bank, localDay, type AppState } from "../store";
import { examMaximum } from "./exam-score";
import { practiceNodes, nodeChildren, territories, projectPreview, type PracticeNode } from "./practice-model";
import { ProgressDashboard } from "./LiveProgress";
import type { ExamResult, ProgressDay, ProgressMetrics } from "./live-progress-model";

const nodes = practiceNodes();
const summaryAreas = [
  ["scenarios", territories[0]], ["algebra", territories[1]], ["geometry", territories[2]],
] as const;

export default function LocalProgress({ state }: { state: AppState }) {
  const evidence = projectPreview(state);
  const areas = summaryAreas.map(([id, territory]) => {
    const families = nodeChildren(nodes, territory).flatMap(({ families }) => families.filter(({ available }) => available));
    const confirmed = families.filter((family) => evidence.families[family.id]?.stage === "confirmed").length;
    return { id, confirmed, target: families.length, earned: confirmed === families.length && confirmed > 0 };
  });
  const activity = new Map<string, ProgressDay>();
  const numbers: Record<string, ProgressMetrics> = {};
  const exams: ExamResult[] = [];
  let answered = 0, correct = 0, independent = 0;
  for (const run of state.history) {
    const day = activity.get(run.day) ?? { day: run.day, answered: 0, correct: 0, independent: 0 };
    for (const item of run.items) {
      if (!item.attempts) continue;
      const metrics = numbers[item.no] ??= { answered_tasks: 0, correct: 0, first_correct: 0, success_rate: null };
      const first = item.correct && item.attempts === 1;
      const alone = first && !item.hinted;
      metrics.answered_tasks++;
      metrics.correct += +item.correct;
      metrics.first_correct += +first;
      day.answered++;
      day.correct += +item.correct;
      day.independent += +alone;
      answered++;
      correct += +item.correct;
      independent += +alone;
    }
    activity.set(run.day, day);
    if (run.mode === "exam") {
      const maximum = examMaximum(run);
      if (maximum !== undefined && maximum > 0) exams.push({ id: run.id, day: run.day, score: run.score, max_points: maximum });
    }
  }

  return <ProgressDashboard nodes={nodes} territories={areas} day={localDay()} streak={state.streak}
    progress={{ ...evidence, numbers, history: [], errors: [], activity: [...activity.values()], exams,
      total: { answered_tasks: answered, correct, first_correct: independent, success_rate: answered ? correct * 100 / answered : null },
    }} journal={(selected) => <LocalJournal state={state} selected={selected} />} />;
}

function LocalJournal({ state, selected }: { state: AppState; selected?: PracticeNode }) {
  const runs = selected ? state.history.filter((run) => run.items.some((item) => selected.number
    ? item.no === selected.number
    : selected.families.some((family) => family.id === bank.get(item.id)?.family))) : state.history;
  return <section className="lp-card" aria-labelledby="local-journal-title">
    <h2 id="local-journal-title">История тренировок</h2>
    {!selected && runs.length > 0 && <a className="lp-link" href="#result">Последняя тренировка</a>}
    {runs.length ? <ol className="lp-journal">{runs.map((run) => <li key={run.id}>
      <div><time dateTime={run.day}>{new Date(run.day + "T12:00:00").toLocaleDateString("ru-RU")}</time>
        <strong>{run.title}</strong><small>{run.independent} самостоятельно</small></div>
      <strong>{run.correct}/{run.total}</strong>
    </li>)}</ol> : <p className="lp-muted">Здесь появятся результаты тренировок.</p>}
  </section>;
}
