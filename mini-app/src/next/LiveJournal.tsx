import { useEffect, useState } from "react";
import { MathText } from "../MathText";
import { api, loadMaterial } from "./api";
import { Action, Sheet } from "./controls";
import { ArrowRight } from "./icons";
import { formatHistoryOutcome, type HistoryEntry } from "./live-progress-model";
import { MaterialImage } from "./material-viewer";
import { examFocusRequest, resultHash, type PracticeCatalog, type PracticeNode, type PracticeRequest } from "./practice-model";
import { examOutcomeLabel, examTypeNext, type ExamOutcome, type ExamProgress } from "./exam-progress";
import "./learning.css";

type Cursor = { before_at: string; before_id: string };
type JournalPage = { entries: HistoryEntry[]; total: number; next: Cursor | null };
type JournalDetail = HistoryEntry & {
  display_prompt: string;
  context: string;
  materials: { id: string; title: string; url: string }[];
  answer_options?: { value: string; text?: string; image?: string }[];
  attempts: { number: number; answer: string; correct: boolean | null }[];
  correct_answer: string | null;
  solution: string[];
  drawing_unavailable: boolean;
  session_id?: string;
  exam_outcome?: ExamOutcome;
};

const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "short", timeZone: "Europe/Moscow",
});

function journalDate(value?: string) {
  const millis = Date.parse(value ?? "");
  return Number.isFinite(millis) ? dateFormat.format(millis) : "";
}

function RecordDetail({ id, replay, exam, launch, busy }: {
  id: string; replay: (id: string) => void; exam?: ExamProgress; launch?: (request: PracticeRequest) => void; busy?: boolean;
}) {
  const [detail, setDetail] = useState<JournalDetail>();
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    void api<JournalDetail>("/journal/" + encodeURIComponent(id), "GET", undefined, controller.signal)
      .then(setDetail, () => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [id, retry]);

  if (error) return <p role="alert">Задание не загрузилось. <button className="lp-link" type="button" onClick={() => {
    setError(false);
    setRetry((count) => count + 1);
  }}>Повторить загрузку</button></p>;
  if (!detail) return <p role="status">Загружаем задание…</p>;

  const graphChoices = !!detail.answer_options?.some((option) => option.image);
  const state = detail.exam_outcome?.type_id && exam?.types[detail.exam_outcome.type_id];
  const difficulty = detail.has_error || detail.exam_outcome?.reason === "helped" || detail.exam_outcome?.reason === "solution";
  const focus = state && difficulty && (state.stage !== "confirmed" || state.review_due) ? state.focus : undefined;
  const next = state && focus?.length ? examTypeNext(state) : undefined;
  return <div className="lp-record">
    <p>{detail.exam_outcome ? examOutcomeLabel(detail.exam_outcome) : formatHistoryOutcome(detail)}</p>
    {detail.exam_outcome && <p>{detail.exam_outcome.text}</p>}
    {detail.session_id && <a className="lp-link" href={resultHash(detail.session_id)}>Итог тренировки <ArrowRight size={16} aria-hidden="true" /></a>}
    {focus?.length && launch ? <div>
      {next && <p>{next}</p>}
      <Action isDisabled={busy} onPress={() => launch(examFocusRequest({ number: detail.number, focus }))}>
        Решить похожую
      </Action>
    </div> : null}
    {detail.has_error && exam && <button className="lp-link" type="button" disabled={busy} onClick={() => replay(id)}>Повторить это условие</button>}
    {detail.context && <details>
      <summary>Общее условие</summary>
      <p><MathText text={detail.context} /></p>
    </details>}
    <div><MathText text={detail.display_prompt} /></div>
    {!graphChoices && detail.materials.map(({ id: materialId, title, url }) => (
      <MaterialImage key={materialId} src={url} label={title} load={loadMaterial} />
    ))}
    {detail.drawing_unavailable && <p>Исходный рисунок недоступен.</p>}
    {!!detail.answer_options?.length && <ol>
      {detail.answer_options.map((option) => <li key={option.value}>
        {option.image
          ? <MaterialImage src={option.image} label={"Вариант " + option.value} load={loadMaterial} />
          : <MathText text={option.text ?? ""} />}
      </li>)}
    </ol>}
    {detail.attempts.length > 0 && <section>
      <h3>Твои ответы</h3>
      <ol>{detail.attempts.map(({ number, answer, correct }) => <li key={number}>
        {answer || "Без ответа"}{correct === null ? "" : correct ? " · верно" : " · неверно"}
      </li>)}</ol>
    </section>}
    {detail.correct_answer && <p>Правильный ответ — <MathText text={detail.correct_answer} /></p>}
    {detail.solution.length > 0 && <details>
      <summary>Разбор</summary>
      {detail.solution.map((step, index) => <p key={index}><MathText text={step} /></p>)}
    </details>}
    {detail.has_error && !exam && <Action onPress={() => replay(id)}>Повторить задание</Action>}
  </div>;
}

export default function LiveJournal({ catalog, selected, replay, exam, launch, busy }: {
  catalog: PracticeCatalog;
  selected?: PracticeNode;
  replay: (id: string) => void;
  exam?: ExamProgress;
  launch?: (request: PracticeRequest) => void;
  busy?: boolean;
}) {
  const [section, setSection] = useState<"history" | "errors">("history");
  const [number, setNumber] = useState(selected?.number && selected.number < 20 ? String(selected.number) : "");
  const [category, setCategory] = useState(selected && !selected.number ? selected.id : "");
  const [type, setType] = useState("");
  const [cursor, setCursor] = useState<Cursor | null>(null);
  const [page, setPage] = useState<JournalPage>();
  const [pending, setPending] = useState(true);
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [open, setOpen] = useState<HistoryEntry>();

  const practical = !number || Number(number) <= 5;
  const numberNode = catalog.numbers.find((node) => String(node.number) === number);
  const story = practical ? catalog.stories.find(({ id }) => id === category) : undefined;
  const topic = numberNode?.topics?.find(({ id }) => id === category);
  const categories = practical ? catalog.stories : (numberNode?.topics ?? []);
  const familyTypes = practical
    ? (story?.families ?? []).filter((item) => !number || String(item.number) === number)
    : (numberNode?.topics?.length ? [] : numberNode?.families ?? []);
  const mathTypes = practical ? [] : (topic ? [topic] : numberNode?.topics ?? [])
    .flatMap((item) => item.types ?? []);
  const familyTypeId = ({ id, type_id }: { id: string; type_id?: string }) => exam ? type_id ?? id : id;
  const practicalOptions = [...new Map(familyTypes.map((family) => [
    familyTypeId(family), { id: familyTypeId(family), title: (exam && family.type_title) || family.title },
  ])).values()];
  const types = mathTypes.length > 0 ? mathTypes : practicalOptions;
  const query = new URLSearchParams({ section });
  if (number) query.set("number", number);
  if (story) query.set("story", story.id);
  if (topic) query.set("topic", topic.id);
  if (type && mathTypes.some(({ id }) => id === type)) query.set("type_id", type);
  else if (type) {
    for (const family of familyTypes.filter((item) => familyTypeId(item) === type)) {
      query.append("family", family.id);
    }
  }
  if (cursor) {
    query.set("before_at", cursor.before_at);
    query.set("before_id", cursor.before_id);
  }
  const queryString = query.toString();

  useEffect(() => {
    const controller = new AbortController();
    void api<JournalPage>("/journal?" + queryString, "GET", undefined, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setPage((previous) => ({
          ...result, entries: cursor && previous ? [...previous.entries, ...result.entries] : result.entries,
        }));
        setPending(false);
      }, () => {
        if (controller.signal.aborted) return;
        setError(true);
        setPending(false);
      });
    return () => controller.abort();
  }, [queryString, cursor, retry]);

  function reset() {
    setPage(undefined);
    setCursor(null);
    setPending(true);
    setError(false);
  }

  return <section className="lp-card" aria-labelledby="lp-journal-title">
    <h2 id="lp-journal-title">Журнал заданий</h2>
    <div className="lp-segment" role="group" aria-label="Раздел журнала">
      {([["history", "Решения"], ["errors", "Ошибки"]] as const).map(([id, label]) => (
        <button key={id} type="button" aria-pressed={section === id} onClick={() => {
          if (section !== id) { reset(); setSection(id); }
        }}>{label}</button>
      ))}
    </div>
    <div className="lp-journal-filters">
      <label>Номер<select aria-label="Номер" value={number} onChange={(event) => {
        reset(); setNumber(event.target.value); setCategory(""); setType("");
      }}>
        <option value="">Все номера</option>
        {Array.from({ length: 19 }, (_, i) => <option key={i + 1} value={i + 1}>№{i + 1}</option>)}
      </select></label>
      {categories.length > 0 && <label>Категория<select aria-label="Категория" value={category} onChange={(event) => {
        reset(); setCategory(event.target.value); setType("");
      }}>
        <option value="">Все категории</option>
        {categories.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
      </select></label>}
      {types.length > 0 && <label>Тип<select aria-label="Тип" value={type} onChange={(event) => {
        reset(); setType(event.target.value);
      }}>
        <option value="">Все типы</option>
        {types.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
      </select></label>}
    </div>
    {page?.entries.length ? <>
      <p className="lp-muted" role="status">Показано {page.entries.length} из {page.total}</p>
      <ol className="lp-journal">
        {page.entries.map((entry) => <li key={entry.record_id}>
          <div><time dateTime={entry.issued_at}>{journalDate(entry.issued_at)}</time>
            <strong>№{entry.number}{entry.family_name ? ` · ${entry.family_name}` : ""}</strong>
            <small>{formatHistoryOutcome(entry)}</small></div>
          <button type="button" className="lp-link" aria-label={`Открыть №${entry.number} · ${entry.family_name ?? "Задание"}`}
            onClick={() => setOpen(entry)}>Открыть <ArrowRight size={16} /></button>
        </li>)}
      </ol>
      {page.next && !pending && !error && <button className="lp-link" type="button" onClick={() => {
        setPending(true);
        setCursor(page.next);
      }}>Загрузить ещё</button>}
    </> : !error && !pending && <p className="lp-muted">{number || category || type ? "По этим фильтрам заданий нет."
      : section === "errors" ? "В журнале пока нет ошибок." : "Здесь появятся задания из твоих тренировок."}</p>}
    {pending && <p className="lp-muted" role="status">Загружаем журнал…</p>}
    {error && <p role="alert">Журнал не загрузился. <button className="lp-link" type="button" onClick={() => {
      setError(false);
      setPending(true);
      setRetry((count) => count + 1);
    }}>Повторить загрузку</button></p>}
    <Sheet title={open?.family_name ? `№${open.number} · ${open.family_name}` : "Задание"}
      open={!!open} onOpenChange={(visible) => { if (!visible) setOpen(undefined); }}>
      {open && <RecordDetail key={open.record_id} id={open.record_id} replay={(id) => {
        setOpen(undefined);
        replay(id);
      }} exam={exam} busy={busy} launch={launch && ((request) => {
        setOpen(undefined);
        launch(request);
      })} />}
    </Sheet>
  </section>;
}
